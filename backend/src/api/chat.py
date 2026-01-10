from fastapi import APIRouter, Form, File, UploadFile, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
import logging

from src.config import settings
from src.database import get_db
from src.dependencies import verify_rate_limit
from src.models.models import QueryResponse
from src.services import conversation_service, document_service
from src.services.ai_service import AIService
from src.services.cache_service import cache_manager
from src.services.llm import LLMError

router = APIRouter()
logger = logging.getLogger(__name__)
ai_service = AIService()


@router.post("/query", response_model=QueryResponse)
async def process_query(
    query: str = Form(...),
    session_id: Optional[str] = Form(None),
    files: List[UploadFile] = File(None),
    db: AsyncSession = Depends(get_db),
    _=Depends(verify_rate_limit),
):
    try:
        # Recupera la conversazione o creane una nuova
        conversation = await conversation_service.get_or_create(db, session_id)
        session_id = conversation.id

        # Salva ed elabora i file allegati
        documents = []
        for file in files or []:
            documents.append(await document_service.ingest_upload(db, file))

        # Controlla cache
        cache_key = cache_manager.generate_key(
            session_id, query, [{"filename": d.filename, "size": d.size} for d in documents]
        )
        cached_response = await cache_manager.get(cache_key)

        if cached_response:
            answer, sources, cached = cached_response["answer"], cached_response["sources"], True
        else:
            history = await conversation_service.get_history(db, session_id)
            chunks = await document_service.get_chunks(db, [d.id for d in documents])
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

    except HTTPException:
        raise
    except LLMError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))
    except Exception:
        logger.exception("Errore durante l'elaborazione della query")
        raise HTTPException(status_code=500, detail="Errore interno del server")
