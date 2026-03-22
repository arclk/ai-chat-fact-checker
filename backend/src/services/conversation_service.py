from datetime import datetime, timezone

from sqlalchemy import delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.db_models import Conversation, Document, Message, conversation_documents
from src.services.llm import ChatMessage


def make_title(text: str, max_length: int = 60) -> str:
    """Titolo leggibile dalla prima domanda: una riga, troncata su un confine di parola"""
    title = " ".join(text.split())
    if len(title) <= max_length:
        return title
    cut = title[:max_length].rsplit(" ", 1)[0] or title[:max_length]
    return cut.rstrip(" ,;:.") + "…"


async def get_or_create(db: AsyncSession, conversation_id: str | None) -> Conversation:
    if conversation_id:
        conversation = await db.get(Conversation, conversation_id)
        if conversation:
            return conversation
    conversation = Conversation(id=conversation_id) if conversation_id else Conversation()
    db.add(conversation)
    await db.flush()
    return conversation


async def list_with_counts(db: AsyncSession) -> list[tuple[Conversation, int]]:
    message_count = (
        select(func.count(Message.id))
        .where(Message.conversation_id == Conversation.id)
        .scalar_subquery()
    )
    result = await db.execute(
        select(Conversation, message_count).order_by(Conversation.updated_at.desc())
    )
    return list(result.all())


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
    conversation.updated_at = datetime.now(timezone.utc)
    await db.flush()
    return message


async def get_messages(db: AsyncSession, conversation_id: str) -> list[Message]:
    result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at)
    )
    return list(result.scalars().all())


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


async def get_document_ids(db: AsyncSession, conversation_id: str) -> list[str]:
    result = await db.execute(
        select(conversation_documents.c.document_id)
        .where(conversation_documents.c.conversation_id == conversation_id)
    )
    return list(result.scalars().all())


async def set_document_ids(db: AsyncSession, conversation_id: str, document_ids: list[str]) -> list[str]:
    """Salva la selezione di documenti della conversazione (ignorando id inesistenti)"""
    valid = []
    if document_ids:
        result = await db.execute(select(Document.id).where(Document.id.in_(document_ids)))
        existing = set(result.scalars().all())
        valid = [d for d in dict.fromkeys(document_ids) if d in existing]

    await db.execute(
        delete(conversation_documents).where(conversation_documents.c.conversation_id == conversation_id)
    )
    if valid:
        await db.execute(
            insert(conversation_documents),
            [{"conversation_id": conversation_id, "document_id": d} for d in valid],
        )
    return valid
