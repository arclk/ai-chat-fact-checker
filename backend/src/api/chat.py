from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
import logging

from src.config import settings
from src.database import get_db
from src.dependencies import get_current_user, verify_rate_limit
from src.models.db_models import User
from src.models.models import QueryRequest, QueryResponse
from src.services import conversation_service, document_service
from src.services.ai_service import AIService
from src.services.cache_service import cache_manager
from src.services.llm import LLMError

router = APIRouter()
logger = logging.getLogger(__name__)
ai_service = AIService()


@router.post("/query", response_model=QueryResponse)
async def process_query(
    request: QueryRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _=Depends(verify_rate_limit),
):
    query = request.query.strip()

    # Recupera la conversazione dell'utente o creane una nuova
    if request.conversation_id:
        conversation = await conversation_service.get_owned(db, user, request.conversation_id)
    else:
        conversation = await conversation_service.create(db, user)
    conversation_id = conversation.id

    try:
        # Documenti su cui verificare la risposta: la selezione inviata (che viene
        # salvata sulla conversazione) o quella già salvata; se vuota tutta la libreria
        if request.document_ids is not None:
            selected = await conversation_service.set_document_ids(
                db, conversation, request.document_ids
            )
        else:
            selected = await conversation_service.get_document_ids(db, conversation_id)
        document_ids = selected or await document_service.all_document_ids(db, user)

        # Controlla cache
        cache_key = cache_manager.generate_key(conversation_id, query, document_ids)
        cached_response = await cache_manager.get(cache_key)

        if cached_response:
            answer, sources, cached = cached_response["answer"], cached_response["sources"], True
        else:
            history = await conversation_service.get_history(db, conversation_id)
            chunks = await document_service.get_chunks(db, user, document_ids)
            answer, source_models = await ai_service.generate_response(
                query, chunks, history=history
            )
            sources = [s.model_dump() for s in source_models]
            cached = False
            await cache_manager.set(
                cache_key, {"answer": answer, "sources": sources}, ttl=settings.CACHE_TTL
            )

        # Salva domanda e risposta; la prima domanda diventa il titolo
        if not conversation.title:
            conversation.title = conversation_service.make_title(query)
        await conversation_service.add_message(db, conversation, "user", query)
        message = await conversation_service.add_message(
            db, conversation, "assistant", answer, sources=sources, cached=cached
        )
        await db.commit()

        return QueryResponse(
            answer=answer,
            sources=sources,
            conversation_id=conversation_id,
            message_id=message.id,
            cached=cached,
        )

    except LLMError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))
    except Exception:
        logger.exception("Errore durante l'elaborazione della query")
        raise HTTPException(status_code=500, detail="Errore interno del server")
