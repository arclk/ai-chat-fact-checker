import logging
import uuid
from pathlib import Path

import aiofiles
from fastapi import HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.models.db_models import Document, DocumentChunk, DocumentImage, User
from src.services.chunking import chunk_pages
from src.services import image_service
from src.services.image_markers import page_text
from src.services.llm import get_llm
from src.services.pdf_service import PDFProcessingError, extract_pages
from src.utils.helpers import sanitize_filename

logger = logging.getLogger(__name__)


async def ingest_upload(db: AsyncSession, file: UploadFile, user: User) -> Document:
    """Valida e salva un PDF caricato: estrae testo e immagini, fa descrivere le
    immagini al modello e crea documento, chunk e immagini"""
    file_ext = Path(file.filename or "").suffix.lower()
    if file_ext not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(400, f"Tipo file {file_ext or 'sconosciuto'} non permesso")

    content = await file.read()
    if len(content) > settings.MAX_FILE_SIZE:
        raise HTTPException(400, f"{file.filename}: file troppo grande")

    try:
        contents = extract_pages(
            content,
            with_images=settings.IMAGE_EXTRACTION,
            max_images=settings.MAX_IMAGES_PER_DOCUMENT,
            min_image_size=settings.IMAGE_MIN_SIZE,
        )
    except PDFProcessingError as e:
        raise HTTPException(400, f"{file.filename}: {e}")

    # Le immagini descritte entrano nel testo, nel punto in cui compaiono nella pagina
    images = await image_service.prepare_images(contents)
    markers = {image.record.position: image.marker for image in images}
    pages = [page_text(page, markers) for page in contents]

    chunks = chunk_pages(pages, settings.CHUNK_SIZE, settings.CHUNK_OVERLAP)
    if not chunks:
        logger.warning("%s non contiene testo estraibile (PDF scansionato?)", file.filename)

    doc_id = str(uuid.uuid4())
    file_path = settings.UPLOAD_DIR / f"{doc_id}_{sanitize_filename(file.filename)}"
    async with aiofiles.open(file_path, "wb") as f:
        await f.write(content)
    await image_service.save_files(images)

    document = Document(
        id=doc_id,
        user_id=user.id,
        filename=file.filename,
        stored_path=str(file_path),
        size=len(content),
        page_count=len(pages),
        chunks=[
            DocumentChunk(chunk_index=c.index, page_number=c.page_number, text=c.text)
            for c in chunks
        ],
        images=[image.record for image in images],
        # il wiki viene scritto in background dopo il salvataggio (wiki_service.schedule)
        wiki_status=None if get_llm().offline else "pending",
    )
    db.add(document)
    await db.flush()
    return document


async def delete_document(db: AsyncSession, document: Document) -> None:
    result = await db.execute(
        select(DocumentImage.stored_path).where(DocumentImage.document_id == document.id)
    )
    image_service.delete_files(list(result.scalars().all()))
    Path(document.stored_path).unlink(missing_ok=True)
    await db.delete(document)


async def get_owned(db: AsyncSession, user: User, document_id: str) -> Document:
    document = await db.get(Document, document_id)
    if document is None or document.user_id != user.id:
        raise HTTPException(404, "Documento non trovato")
    return document


async def all_document_ids(db: AsyncSession, user: User) -> list[str]:
    result = await db.execute(select(Document.id).where(Document.user_id == user.id))
    return list(result.scalars().all())


async def get_chunks(db: AsyncSession, user: User, document_ids: list[str]) -> list[dict]:
    """Chunk dei documenti indicati (solo se dell'utente), nell'ordine dei documenti"""
    if not document_ids:
        return []
    result = await db.execute(
        select(DocumentChunk, Document.filename)
        .join(Document)
        .where(DocumentChunk.document_id.in_(document_ids), Document.user_id == user.id)
        .order_by(DocumentChunk.document_id, DocumentChunk.chunk_index)
    )
    return [
        {
            "id": chunk.id,
            "document_id": chunk.document_id,
            "chunk_index": chunk.chunk_index,
            "filename": filename,
            "page_number": chunk.page_number,
            "text": chunk.text,
        }
        for chunk, filename in result.all()
    ]


async def index_signature(db: AsyncSession, document_ids: list[str]) -> str:
    """Quali documenti hanno il wiki pronto: cambia quando un wiki viene completato,
    così le risposte date prima (con la ricerca per parole chiave) non vengono riusate"""
    if not document_ids:
        return ""
    result = await db.execute(
        select(Document.id).where(Document.id.in_(document_ids), Document.wiki_status == "ready")
    )
    return "wiki:" + ",".join(sorted(result.scalars().all()))


async def get_wikis(db: AsyncSession, user: User, document_ids: list[str]) -> list[dict]:
    """Wiki pronti dei documenti indicati: [{"document_id", "filename", "wiki"}]"""
    if not document_ids:
        return []
    result = await db.execute(
        select(Document.id, Document.filename, Document.wiki)
        .where(
            Document.id.in_(document_ids),
            Document.user_id == user.id,
            Document.wiki_status == "ready",
        )
        .order_by(Document.id)
    )
    return [
        {"document_id": document_id, "filename": filename, "wiki": wiki}
        for document_id, filename, wiki in result.all()
        if wiki
    ]
