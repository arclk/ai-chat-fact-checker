import json
import logging
import uuid
from dataclasses import dataclass

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from src import database
from src.config import settings
from src.database import get_db
from src.dependencies import verify_rate_limit
from src.models.db_models import User
from src.models.models import QueryRequest, QueryResponse
from src.services import conversation_service, document_service
from src.services.ai_service import AIService
from src.services.cache_service import cache_manager
from src.services.llm import ChatMessage, LLMError

router = APIRouter()
logger = logging.getLogger(__name__)
ai_service = AIService()


@dataclass
class Turn:
    """Domanda da elaborare, con quello che serve per rispondere e poi salvarla"""

    query: str
    conversation_id: str
    is_new: bool
    # Documenti su cui cercare gli estratti
    document_ids: list[str]
    # Selezione da salvare sulla conversazione (None = lascia quella salvata)
    selection: list[str] | None
    cache_key: str


async def prepare_turn(db: AsyncSession, user: User, request: QueryRequest) -> Turn:
    """Legge quello che serve senza scrivere nel database.

    Le scritture avvengono tutte a risposta pronta (save_turn): la generazione può
    durare decine di secondi e con SQLite una transazione aperta in scrittura
    bloccherebbe le richieste degli altri utenti per tutto quel tempo."""
    if request.conversation_id:
        conversation = await conversation_service.get_owned(db, user, request.conversation_id)
        conversation_id, is_new = conversation.id, False
    else:
        conversation_id, is_new = str(uuid.uuid4()), True

    # Documenti su cui verificare la risposta: la selezione inviata (che verrà
    # salvata sulla conversazione) o quella già salvata; se vuota tutta la libreria
    selection = None
    if request.document_ids is not None:
        selection = await conversation_service.owned_document_ids(db, user.id, request.document_ids)
        selected = selection
    elif is_new:
        selected = []
    else:
        selected = await conversation_service.get_document_ids(db, conversation_id)
    document_ids = selected or await document_service.all_document_ids(db, user)

    query = request.query.strip()
    return Turn(
        query=query,
        conversation_id=conversation_id,
        is_new=is_new,
        document_ids=document_ids,
        selection=selection,
        cache_key=cache_manager.generate_key(
            conversation_id,
            query,
            document_ids,
            variant=await document_service.index_signature(db, document_ids),
        ),
    )


async def load_context(
    db: AsyncSession, user: User, turn: Turn
) -> tuple[list[ChatMessage], list[dict], list[dict]]:
    """Cronologia della conversazione, chunk e wiki dei documenti selezionati"""
    history = [] if turn.is_new else await conversation_service.get_history(db, turn.conversation_id)
    chunks = await document_service.get_chunks(db, user, turn.document_ids)
    wikis = await document_service.get_wikis(db, user, turn.document_ids)
    return history, chunks, wikis


async def save_turn(
    db: AsyncSession,
    user: User,
    turn: Turn,
    answer: str,
    sources: list[dict],
    images: list[dict],
    cached: bool,
) -> str:
    """Salva domanda e risposta in un'unica transazione; restituisce l'id della risposta"""
    if turn.is_new:
        conversation = await conversation_service.create(db, user, conversation_id=turn.conversation_id)
    else:
        # 404 se la conversazione è stata eliminata mentre la risposta veniva generata
        conversation = await conversation_service.get_owned(db, user, turn.conversation_id)
    if turn.selection is not None:
        await conversation_service.set_document_ids(db, conversation, turn.selection)

    # La prima domanda diventa il titolo
    if not conversation.title:
        conversation.title = conversation_service.make_title(turn.query)
    await conversation_service.add_message(db, conversation, "user", turn.query)
    message = await conversation_service.add_message(
        db, conversation, "assistant", answer, sources=sources, images=images, cached=cached
    )
    await db.commit()
    return message.id


async def cache_answer(turn: Turn, answer: str, sources: list[dict], images: list[dict]) -> None:
    await cache_manager.set(
        turn.cache_key,
        {"answer": answer, "sources": sources, "images": images},
        ttl=settings.CACHE_TTL,
    )


def cached_answer(cached: dict) -> tuple[str, list[dict], list[dict]]:
    return cached["answer"], cached["sources"], cached.get("images", [])


@router.post("/query", response_model=QueryResponse)
async def process_query(
    request: QueryRequest,
    user: User = Depends(verify_rate_limit),
    db: AsyncSession = Depends(get_db),
):
    turn = await prepare_turn(db, user, request)

    try:
        cached_response = await cache_manager.get(turn.cache_key)
        if cached_response:
            answer, sources, images = cached_answer(cached_response)
            cached = True
        else:
            history, chunks, wikis = await load_context(db, user, turn)
            answer, source_models, image_models = await ai_service.generate_response(
                turn.query, chunks, history=history, wikis=wikis
            )
            sources = [s.model_dump() for s in source_models]
            images = [i.model_dump() for i in image_models]
            cached = False
            await cache_answer(turn, answer, sources, images)

        message_id = await save_turn(db, user, turn, answer, sources, images, cached)

    except LLMError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))
    except HTTPException:
        raise
    except Exception:
        logger.exception("Errore durante l'elaborazione della query")
        raise HTTPException(status_code=500, detail="Errore interno del server")

    return QueryResponse(
        answer=answer,
        sources=sources,
        images=images,
        conversation_id=turn.conversation_id,
        message_id=message_id,
        cached=cached,
    )


def sse(event: str, data: dict) -> str:
    """Evento Server-Sent Events; il JSON sta su una riga sola"""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


STREAM_DESCRIPTION = """Come `/query`, ma la risposta arriva come Server-Sent Events mentre viene generata:

- `images` `{"images": [...]}`, se gli estratti contengono immagini: quelle che la risposta può inserire con il segnaposto `[img:n]`
- `delta` `{"text": "..."}` per ogni pezzo di testo
- `done` con gli stessi campi della risposta di `/query`: la risposta completa, le fonti citate, le immagini inserite e gli id
- `error` `{"detail": "...", "status_code": 503}` se la generazione non va a buon fine

Domanda e risposta vengono salvate solo con `done`."""


@router.post(
    "/query/stream",
    description=STREAM_DESCRIPTION,
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def stream_query(
    request: QueryRequest,
    user: User = Depends(verify_rate_limit),
    db: AsyncSession = Depends(get_db),
):
    # Gli errori di validazione (conversazione inesistente, ...) arrivano
    # come normali risposte HTTP, prima che lo stream cominci
    turn = await prepare_turn(db, user, request)
    cached_response = await cache_manager.get(turn.cache_key)
    history, chunks, wikis = [], [], []
    if not cached_response:
        history, chunks, wikis = await load_context(db, user, turn)

    async def events():
        try:
            if cached_response:
                answer, sources, images = cached_answer(cached_response)
                cached = True
            else:
                stream = await ai_service.stream_response(
                    turn.query, chunks, history=history, wikis=wikis
                )
                # Le immagini che il modello può inserire arrivano prima del testo,
                # così il client le mostra appena compare il loro segnaposto
                if stream.available_images:
                    available = [i.model_dump() for i in stream.available_images]
                    yield sse("images", {"images": available})
                async for delta in stream:
                    yield sse("delta", {"text": delta})
                answer = stream.text
                sources = [s.model_dump() for s in stream.sources()]
                images = [i.model_dump() for i in stream.images()]
                cached = False
                await cache_answer(turn, answer, sources, images)

            # Sessione propria: quella della richiesta non va usata dopo l'inizio della risposta
            async with database.SessionLocal() as session:
                message_id = await save_turn(session, user, turn, answer, sources, images, cached)

            done = QueryResponse(
                answer=answer,
                sources=sources,
                images=images,
                conversation_id=turn.conversation_id,
                message_id=message_id,
                cached=cached,
            )
            yield sse("done", done.model_dump(mode="json"))

        except LLMError as e:
            yield sse("error", {"detail": str(e), "status_code": e.status_code})
        except HTTPException as e:
            yield sse("error", {"detail": e.detail, "status_code": e.status_code})
        except Exception:
            logger.exception("Errore durante lo streaming della risposta")
            yield sse("error", {"detail": "Errore interno del server", "status_code": 500})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        # niente cache né buffering da parte di eventuali proxy
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
