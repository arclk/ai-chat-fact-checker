from fastapi import APIRouter
from datetime import datetime
from pathlib import Path

from src.config import settings
from src.services.cache_service import cache_manager

router = APIRouter()

@router.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "cache_entries": len(cache_manager.cache),
        "upload_dir_exists": settings.UPLOAD_DIR.exists()
    }

@router.get("/stats")
async def get_stats():
    # Calcola dimensione upload directory
    upload_size = 0
    file_count = 0
    if settings.UPLOAD_DIR.exists():
        for file in settings.UPLOAD_DIR.glob("*"):
            if file.is_file():
                upload_size += file.stat().st_size
                file_count += 1
    
    return {
        "cache": {
            "entries": len(cache_manager.cache),
            "expired": sum(1 for v in cache_manager.cache.values() 
                          if v.get("expires", datetime.now()) < datetime.now())
        },
        "uploads": {
            "total_files": file_count,
            "total_size_bytes": upload_size,
            "total_size_mb": round(upload_size / (1024 * 1024), 2)
        },
        "limits": {
            "max_file_size": settings.MAX_FILE_SIZE,
            "allowed_extensions": list(settings.ALLOWED_EXTENSIONS),
            "cache_ttl": settings.CACHE_TTL
        },
        "timestamp": datetime.now().isoformat()
    }