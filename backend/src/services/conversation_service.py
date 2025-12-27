from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.db_models import Conversation, Message
from src.services.llm import ChatMessage


async def get_or_create(db: AsyncSession, conversation_id: str | None) -> Conversation:
    if conversation_id:
        conversation = await db.get(Conversation, conversation_id)
        if conversation:
            return conversation
    conversation = Conversation(id=conversation_id) if conversation_id else Conversation()
    db.add(conversation)
    await db.flush()
    return conversation


async def add_message(
    db: AsyncSession,
    conversation: Conversation,
    role: str,
    content: str,
    sources: list[dict] | None = None,
    cached: bool = False,
) -> Message:
    message = Message(
        conversation_id=conversation.id,
        role=role,
        content=content,
        sources=sources,
        cached=cached,
    )
    db.add(message)
    await db.flush()
    return message


async def get_history(db: AsyncSession, conversation_id: str, limit: int = 20) -> list[ChatMessage]:
    """Ultimi `limit` messaggi in ordine cronologico, a partire da un messaggio utente"""
    result = await db.execute(
        select(Message.role, Message.content)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.desc())
        .limit(limit)
    )
    rows = list(reversed(result.all()))
    while rows and rows[0].role != "user":
        rows = rows[1:]
    return [{"role": r.role, "content": r.content} for r in rows]


async def count_messages(db: AsyncSession, conversation_id: str) -> int:
    result = await db.execute(
        select(func.count()).select_from(Message).where(Message.conversation_id == conversation_id)
    )
    return result.scalar_one()


async def clear_messages(db: AsyncSession, conversation_id: str) -> None:
    await db.execute(delete(Message).where(Message.conversation_id == conversation_id))
