from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List

from src.database import get_db
from src.models.db_models import Document
from src.models.models import UploadResponse
from src.services import document_service

router = APIRouter()


@router.post("/upload", response_model=List[UploadResponse])
async def upload_files(files: List[UploadFile] = File(...), db: AsyncSession = Depends(get_db)):
    if not files:
        raise HTTPException(400, "Nessun file fornito")

    documents = [await document_service.ingest_upload(db, file) for file in files]
    await db.commit()

    return [
        UploadResponse(filename=d.filename, size=d.size, file_id=d.id)
        for d in documents
    ]


@router.delete("/upload/{file_id}")
async def delete_file(file_id: str, db: AsyncSession = Depends(get_db)):
    document = await db.get(Document, file_id)
    if document is None:
        raise HTTPException(404, "File non trovato")

    await document_service.delete_document(db, document)
    await db.commit()
    return {"message": f"File {file_id} eliminato"}
