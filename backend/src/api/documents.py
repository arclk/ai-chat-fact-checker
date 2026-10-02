from pathlib import Path
from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database import get_db
from src.dependencies import get_current_user
from src.models.db_models import Document, DocumentChunk, DocumentImage, User
from src.models.models import DocumentOut, DocumentWikiOut, WikiTopicOut
from src import database
from src.services import document_service, wiki_service
from src.services.llm import get_llm

router = APIRouter(prefix="/documents", tags=["documents"])


def _to_out(document: Document, chunk_count: int, image_count: int) -> DocumentOut:
    return DocumentOut(
        id=document.id,
        filename=document.filename,
        size=document.size,
        page_count=document.page_count,
        chunk_count=chunk_count,
        image_count=image_count,
        index_status=_index_status(document),
        created_at=document.created_at,
    )


def _index_status(document: Document) -> str:
    if document.wiki_status == "ready":
        return "ready"
    if get_llm().offline:
        return "keywords"  # senza un modello il wiki non si può costruire
    return document.wiki_status or "pending"


def _count(model, document_id):
    return select(func.count(model.id)).where(model.document_id == document_id)


@router.get("", response_model=List[DocumentOut])
async def list_documents(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(
            Document,
            _count(DocumentChunk, Document.id).scalar_subquery(),
            _count(DocumentImage, Document.id).scalar_subquery(),
        )
        .where(Document.user_id == user.id)
        .order_by(Document.created_at.desc())
    )
    return [_to_out(doc, chunks, images) for doc, chunks, images in result.all()]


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
    # il wiki dei nuovi documenti viene scritto in background
    wiki_service.schedule(database.SessionLocal)
    return [_to_out(d, len(d.chunks), len(d.images)) for d in documents]


@router.get("/{document_id}", response_model=DocumentOut)
async def get_document(
    document_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    document = await document_service.get_owned(db, user, document_id)
    chunk_count = await db.scalar(_count(DocumentChunk, document_id))
    image_count = await db.scalar(_count(DocumentImage, document_id))
    return _to_out(document, chunk_count, image_count)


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


@router.get("/{document_id}/wiki", response_model=DocumentWikiOut)
async def get_document_wiki(
    document_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Riassunto e argomenti del documento, con le pagine che li coprono"""
    document = await document_service.get_owned(db, user, document_id)
    status = _index_status(document)
    if status != "ready" or not document.wiki:
        return DocumentWikiOut(status=status)

    result = await db.execute(
        select(DocumentChunk.chunk_index, DocumentChunk.page_number)
        .where(DocumentChunk.document_id == document_id)
    )
    page_of = dict(result.all())
    wiki = document.wiki
    return DocumentWikiOut(
        status=status,
        summary=wiki.get("riassunto") or None,
        languages=wiki.get("lingue") or [],
        topics=[
            WikiTopicOut(
                title=topic["titolo"],
                summary=topic.get("riassunto", ""),
                keywords=topic.get("parole_chiave", []),
                questions=topic.get("domande", []),
                pages=sorted({page_of[c] for c in topic.get("chunk", []) if c in page_of}),
            )
            for topic in wiki.get("argomenti", [])
        ],
    )


@router.get("/{document_id}/images/{image_id}")
async def get_document_image(
    document_id: str,
    image_id: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Immagine estratta dal documento"""
    await document_service.get_owned(db, user, document_id)
    image = await db.get(DocumentImage, image_id)
    if image is None or image.document_id != document_id or not Path(image.stored_path).exists():
        raise HTTPException(404, "Immagine non trovata")
    return FileResponse(
        image.stored_path,
        media_type=image.media_type,
        # le immagini non cambiano mai: il browser può tenerle
        headers={"Cache-Control": "private, max-age=86400"},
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
