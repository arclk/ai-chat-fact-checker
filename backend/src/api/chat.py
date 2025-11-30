from fastapi import APIRouter, Form, File, UploadFile, HTTPException, Depends
from typing import List, Optional
import logging
import uuid

from src.models.models import QueryResponse, Source
from src.services.ai_service import AIService
from src.services.file_service import FileService
from src.services.cache_service import cache_manager
from src.services.history_service import history_service
from src.services.llm import LLMError
from src.dependencies import verify_rate_limit
from src.config import settings

router = APIRouter()
logger = logging.getLogger(__name__)
ai_service = AIService()
file_service = FileService()

@router.post("/query", response_model=QueryResponse)
async def process_query(
    query: str = Form(...),
    session_id: Optional[str] = Form(None),
    files: List[UploadFile] = File(None),
    _ = Depends(verify_rate_limit)
):
    try:
        # Genera session_id se non esiste
        if not session_id:
            session_id = str(uuid.uuid4())
        
        # Processa file se presenti
        processed_files = []
        if files:
            for file in files:
                file_data = await file_service.process_file(file)
                processed_files.append(file_data)
        
        # Controlla cache
        cache_key = cache_manager.generate_key(session_id, query, processed_files)
        cached_response = await cache_manager.get(cache_key)
        
        if cached_response:
            history_service.append(session_id, query, cached_response["answer"])
            return QueryResponse(**cached_response, session_id=session_id, cached=True)
        
        # Genera risposta AI
        answer, sources = await ai_service.generate_response(
            query,
            processed_files,
            history=history_service.get(session_id),
        )
        history_service.append(session_id, query, answer)
        
        # Salva in cache
        await cache_manager.set(cache_key, {
            "answer": answer,
            "sources": [s.model_dump() for s in sources]
        }, ttl=settings.CACHE_TTL)

        response = QueryResponse(
            answer=answer,
            sources=sources,
            session_id=session_id,
            cached=False
        )
        
        return response
        
    except HTTPException:
        raise
    except LLMError as e:
        raise HTTPException(status_code=e.status_code, detail=str(e))
    except Exception:
        logger.exception("Errore durante l'elaborazione della query")
        raise HTTPException(status_code=500, detail="Errore interno del server")