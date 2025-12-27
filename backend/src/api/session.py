from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
import logging

from src.database import get_db
from src.models.db_models import Conversation
from src.services import conversation_service
from src.services.cache_service import cache_manager

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/session/{session_id}/clear")
async def clear_session(session_id: str, db: AsyncSession = Depends(get_db)):
    logger.info(f"Clearing session: {session_id}")

    removed = cache_manager.clear_session(session_id)
    logger.info(f"Removed {removed} cache entries")

    await conversation_service.clear_messages(db, session_id)
    await db.commit()

    return {
        "message": f"Session {session_id} cleared successfully",
        "success": True
    }


@router.get("/session/{session_id}")
async def get_session(session_id: str, db: AsyncSession = Depends(get_db)):
    conversation = await db.get(Conversation, session_id)
    if conversation is None:
        conversation = await conversation_service.get_or_create(db, session_id)
        await db.commit()

    return {
        "session_id": conversation.id,
        "created_at": conversation.created_at.isoformat(),
        "message_count": await conversation_service.count_messages(db, conversation.id),
    }
