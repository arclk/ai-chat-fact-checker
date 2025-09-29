from fastapi import UploadFile, HTTPException
from pathlib import Path
import uuid
import aiofiles

from src.config import settings

class FileService:
    async def process_file(self, file: UploadFile) -> dict:
        # Valida estensione
        file_ext = Path(file.filename).suffix.lower()
        if file_ext not in settings.ALLOWED_EXTENSIONS:
            raise HTTPException(400, f"Tipo file {file_ext} non permesso")
        
        # Valida dimensione
        if file.size > settings.MAX_FILE_SIZE:
            raise HTTPException(400, "File troppo grande")
        
        # Salva file
        file_id = str(uuid.uuid4())[:8]
        file_path = settings.UPLOAD_DIR / f"{file_id}_{file.filename}"
        
        async with aiofiles.open(file_path, 'wb') as f:
            content = await file.read()
            await f.write(content)
        
        # Mock processing
        return {
            "filename": file.filename,
            "file_id": file_id,
            "path": str(file_path),
            "size": file.size,
            "content": f"Contenuto estratto da {file.filename}"
        }
    
    async def delete_file(self, file_path: str):
        try:
            Path(file_path).unlink()
        except:
            pass