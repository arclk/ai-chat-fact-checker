from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database import get_db
from src.dependencies import get_current_user
from src.models.db_models import Document, DocumentChunk, User
from src.models.models import DocumentOut
from src.services import document_service
from src.services.embeddings import get_embedder

router = APIRouter(prefix="/documents", tags=["documents"])


def _to_out(document: Document, chunk_count: int) -> DocumentOut:
    return DocumentOut(
        id=document.id,
        filename=document.filename,
        size=document.size,
        page_count=document.page_count,
        chunk_count=chunk_count,
        indexed=document.embedding_model == get_embedder().name,
        created_at=document.created_at,
    )


@router.get("", response_model=List[DocumentOut])
async def list_documents(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    chunk_count = (
        select(func.count(DocumentChunk.id))
        .where(DocumentChunk.document_id == Document.id)
        .scalar_subquery()
    )
    result = await db.execute(
        select(Document, chunk_count)
        .where(Document.user_id == user.id)
        .order_by(Document.created_at.desc())
    )
    return [_to_out(doc, count) for doc, count in result.all()]


@router.post("", response_model=List[DocumentOut], status_code=201)
async def upload_documents(
    files: List[UploadFile] = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not files:
        raise HTTPException(400, "Nessun file fornito")

    documents = [await document_service.ingest_upload(db, file, user) for file in files]
    await db.commit()
    return [_to_out(d, len(d.chunks)) for d in documents]


@router.get("/{document_id}", response_model=DocumentOut)
async def get_document(
    document_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    document = await document_service.get_owned(db, user, document_id)
    count = await db.scalar(
        select(func.count(DocumentChunk.id)).where(DocumentChunk.document_id == document_id)
    )
    return _to_out(document, count)


@router.get("/{document_id}/file")
async def download_document(
    document_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    document = await document_service.get_owned(db, user, document_id)
    return FileResponse(
        document.stored_path,
        media_type="application/pdf",
        filename=document.filename,
        content_disposition_type="inline",
    )


@router.delete("/{document_id}", status_code=204)
async def delete_document(
    document_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    document = await document_service.get_owned(db, user, document_id)
    await document_service.delete_document(db, document)
    await db.commit()
