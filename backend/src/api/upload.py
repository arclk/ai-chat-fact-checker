from fastapi import APIRouter, File, UploadFile, HTTPException
from typing import List
import uuid

from src.models.models import UploadResponse
from src.services.file_service import FileService

router = APIRouter()
file_service = FileService()

@router.post("/upload", response_model=List[UploadResponse])
async def upload_files(files: List[UploadFile] = File(...)):
    if not files:
        raise HTTPException(400, "Nessun file fornito")
    
    uploaded = []
    for file in files:
        try:
            # Processa file
            file_data = await file_service.process_file(file)
            
            uploaded.append(UploadResponse(
                filename=file.filename,
                size=file_data["size"],
                file_id=file_data["file_id"]
            ))
        except HTTPException:
            raise
        except Exception as e:
            raise HTTPException(400, f"Errore upload {file.filename}: {str(e)}")
    
    return uploaded

@router.delete("/upload/{file_id}")
async def delete_file(file_id: str):
    # Implementare logica di eliminazione
    return {"message": f"File {file_id} eliminato"}