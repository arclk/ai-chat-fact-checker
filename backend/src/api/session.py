from fastapi import APIRouter, HTTPException
from typing import Dict
import logging
from src.services.cache_service import cache_manager
from src.services.history_service import history_service
from datetime import datetime

router = APIRouter()
logger = logging.getLogger(__name__)

# Storage in memoria per le sessioni
sessions_store: Dict[str, dict] = {}

@router.post("/session/{session_id}/clear")
async def clear_session(session_id: str):
    try:
        logger.info(f"Clearing session: {session_id}")
        
        # Rimuovi dalla cache se esiste
        if hasattr(cache_manager, 'cache'):
            # Rimuovi tutte le chiavi associate alla sessione
            keys_to_remove = []
            for key in list(cache_manager.cache.keys()):
                if session_id in key:
                    keys_to_remove.append(key)
            
            for key in keys_to_remove:
                del cache_manager.cache[key]
                logger.info(f"Removed cache key: {key}")
        
        # Rimuovi la cronologia della conversazione
        history_service.clear(session_id)

        # Rimuovi dalla store delle sessioni
        if session_id in sessions_store:
            del sessions_store[session_id]
            logger.info(f"Removed session from store: {session_id}")
        
        return {
            "message": f"Session {session_id} cleared successfully",
            "success": True
        }
        
    except Exception as e:
        logger.error(f"Error clearing session {session_id}: {e}")
        return {
            "message": f"Session clear attempted for {session_id}",
            "success": True,
            "note": "Session may not have existed"
        }

@router.get("/session/{session_id}")
async def get_session(session_id: str):
    if session_id not in sessions_store:
        sessions_store[session_id] = {
            "session_id": session_id,
            "created_at": datetime.now().isoformat()
        }

    return {
        **sessions_store[session_id],
        "message_count": history_service.count(session_id),
    }
