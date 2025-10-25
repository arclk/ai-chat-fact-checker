from fastapi import UploadFile, HTTPException
from pathlib import Path
import uuid
import aiofiles

from src.config import settings
from src.services.pdf_service import extract_pages, full_text, PDFProcessingError
from src.services.chunking import chunk_pages
from src.utils.helpers import sanitize_filename


class FileService:
    async def process_file(self, file: UploadFile) -> dict:
        # Valida estensione
        file_ext = Path(file.filename).suffix.lower()
        if file_ext not in settings.ALLOWED_EXTENSIONS:
            raise HTTPException(400, f"Tipo file {file_ext} non permesso")

        content = await file.read()

        # Valida dimensione
        if len(content) > settings.MAX_FILE_SIZE:
            raise HTTPException(400, "File troppo grande")

        # Estrai testo
        try:
            pages = extract_pages(content)
        except PDFProcessingError as e:
            raise HTTPException(400, f"{file.filename}: {e}")

        # Salva file
        file_id = str(uuid.uuid4())[:8]
        file_path = settings.UPLOAD_DIR / f"{file_id}_{sanitize_filename(file.filename)}"

        async with aiofiles.open(file_path, 'wb') as f:
            await f.write(content)

        return {
            "filename": file.filename,
            "file_id": file_id,
            "path": str(file_path),
            "size": len(content),
            "pages": pages,
            "page_count": len(pages),
            "content": full_text(pages),
            "chunks": chunk_pages(pages, settings.CHUNK_SIZE, settings.CHUNK_OVERLAP),
        }

    async def delete_file(self, file_path: str):
        Path(file_path).unlink(missing_ok=True)
