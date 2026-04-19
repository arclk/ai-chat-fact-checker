from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.database import get_db
from src.dependencies import get_current_user
from src.models.db_models import Conversation, User
from src.models.models import (
    ConversationCreate,
    ConversationDetail,
    ConversationOut,
    ConversationUpdate,
    MessageOut,
)
from src.services import conversation_service
from src.services.cache_service import cache_manager

router = APIRouter(prefix="/conversations", tags=["conversations"])


def _to_out(conversation: Conversation, message_count: int) -> ConversationOut:
    return ConversationOut(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        message_count=message_count,
    )


async def _detail(db: AsyncSession, conversation: Conversation) -> ConversationDetail:
    messages = await conversation_service.get_messages(db, conversation.id)
    return ConversationDetail(
        **_to_out(conversation, len(messages)).model_dump(),
        messages=[MessageOut.model_validate(m) for m in messages],
        document_ids=await conversation_service.get_document_ids(db, conversation.id),
    )


@router.get("", response_model=List[ConversationOut])
async def list_conversations(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = await conversation_service.list_with_counts(db, user)
    return [_to_out(conversation, count) for conversation, count in rows]


@router.post("", response_model=ConversationDetail, status_code=201)
async def create_conversation(
    data: ConversationCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conversation = await conversation_service.create(db, user, data.title)
    await conversation_service.set_document_ids(db, conversation, data.document_ids)
    await db.commit()
    return await _detail(db, conversation)


@router.get("/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await _detail(db, await conversation_service.get_owned(db, user, conversation_id))


@router.patch("/{conversation_id}", response_model=ConversationDetail)
async def update_conversation(
    conversation_id: str,
    data: ConversationUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conversation = await conversation_service.get_owned(db, user, conversation_id)
    if data.title is not None:
        conversation.title = data.title.strip()
    if data.document_ids is not None:
        await conversation_service.set_document_ids(db, conversation, data.document_ids)
    await db.commit()
    return await _detail(db, conversation)


@router.delete("/{conversation_id}", status_code=204)
async def delete_conversation(
    conversation_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conversation = await conversation_service.get_owned(db, user, conversation_id)
    cache_manager.clear_session(conversation.id)
    await db.delete(conversation)
    await db.commit()
