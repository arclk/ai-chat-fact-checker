from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
import logging

from src.config import settings
from src.database import get_db
from src.dependencies import verify_rate_limit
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
    db: AsyncSession = Depends(get_db),
    _=Depends(verify_rate_limit),
):
    query = request.query.strip()
    try:
        # Recupera la conversazione o creane una nuova
        conversation = await conversation_service.get_or_create(db, request.session_id)
        session_id = conversation.id

        # Documenti su cui verificare la risposta: quelli scelti o tutta la libreria
        document_ids = request.document_ids or await document_service.all_document_ids(db)

        # Controlla cache
        cache_key = cache_manager.generate_key(session_id, query, document_ids)
        cached_response = await cache_manager.get(cache_key)

        if cached_response:
            answer, sources, cached = cached_response["answer"], cached_response["sources"], True
        else:
            history = await conversation_service.get_history(db, session_id)
            chunks = await document_service.get_chunks(db, document_ids)
            answer, source_models = await ai_service.generate_response(
                query, chunks, history=history
            )
            sources = [s.model_dump() for s in source_models]
            cached = False
            await cache_manager.set(
                cache_key, {"answer": answer, "sources": sources}, ttl=settings.CACHE_TTL
            )

        # Salva domanda e risposta
        await conversation_service.add_message(db, conversation, "user", query)
        await conversation_service.add_message(
            db, conversation, "assistant", answer, sources=sources, cached=cached
        )
        await db.commit()

        return QueryResponse(answer=answer, sources=sources, session_id=session_id, cached=cached)

    except LLMError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))
    except Exception:
        logger.exception("Errore durante l'elaborazione della query")
        raise HTTPException(status_code=500, detail="Errore interno del server")
