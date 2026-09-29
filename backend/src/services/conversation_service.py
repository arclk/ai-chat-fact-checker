from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.db_models import Conversation, Document, Message, User, conversation_documents
from src.services.llm import ChatMessage


def make_title(text: str, max_length: int = 60) -> str:
    """Titolo leggibile dalla prima domanda: una riga, troncata su un confine di parola"""
    title = " ".join(text.split())
    if len(title) <= max_length:
        return title
    cut = title[:max_length].rsplit(" ", 1)[0] or title[:max_length]
    return cut.rstrip(" ,;:.") + "…"


async def get_owned(db: AsyncSession, user: User, conversation_id: str) -> Conversation:
    """Conversazione dell'utente; 404 anche se esiste ma appartiene ad altri"""
    conversation = await db.get(Conversation, conversation_id)
    if conversation is None or conversation.user_id != user.id:
        raise HTTPException(404, "Conversazione non trovata")
    return conversation


async def create(
    db: AsyncSession, user: User, title: str | None = None, conversation_id: str | None = None
) -> Conversation:
    conversation = Conversation(user_id=user.id, title=title)
    if conversation_id:
        conversation.id = conversation_id
    db.add(conversation)
    await db.flush()
    return conversation


async def list_with_counts(db: AsyncSession, user: User) -> list[tuple[Conversation, int]]:
    message_count = (
        select(func.count(Message.id))
        .where(Message.conversation_id == Conversation.id)
        .scalar_subquery()
    )
    result = await db.execute(
        select(Conversation, message_count)
        .where(Conversation.user_id == user.id)
        .order_by(Conversation.updated_at.desc())
    )
    return list(result.all())


async def add_message(
    db: AsyncSession,
    conversation: Conversation,
    role: str,
    content: str,
    sources: list[dict] | None = None,
    cached: bool = False,
    images: list[dict] | None = None,
) -> Message:
    message = Message(
        conversation_id=conversation.id,
        role=role,
        content=content,
        sources=sources,
        images=images,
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


async def get_document_ids(db: AsyncSession, conversation_id: str) -> list[str]:
    result = await db.execute(
        select(conversation_documents.c.document_id)
        .where(conversation_documents.c.conversation_id == conversation_id)
    )
    return list(result.scalars().all())


async def owned_document_ids(db: AsyncSession, user_id: str, document_ids: list[str]) -> list[str]:
    """Gli id dati che corrispondono a documenti esistenti dell'utente, senza duplicati"""
    if not document_ids:
        return []
    result = await db.execute(
        select(Document.id).where(Document.id.in_(document_ids), Document.user_id == user_id)
    )
    existing = set(result.scalars().all())
    return [d for d in dict.fromkeys(document_ids) if d in existing]


async def set_document_ids(db: AsyncSession, conversation: Conversation, document_ids: list[str]) -> list[str]:
    """Salva la selezione di documenti della conversazione, ignorando id
    inesistenti o di documenti che non appartengono al proprietario"""
    valid = await owned_document_ids(db, conversation.user_id, document_ids)
    await db.execute(
        delete(conversation_documents).where(conversation_documents.c.conversation_id == conversation.id)
    )
    if valid:
        await db.execute(
            insert(conversation_documents),
            [{"conversation_id": conversation.id, "document_id": d} for d in valid],
        )
    return valid
