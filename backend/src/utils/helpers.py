import hashlib
from pathlib import Path
from typing import Any, Dict
import json
from datetime import datetime

def generate_hash(content: str) -> str:
    """Genera hash SHA256 di una stringa"""
    return hashlib.sha256(content.encode()).hexdigest()

def format_file_size(size_bytes: int) -> str:
    """Formatta dimensione file in formato leggibile"""
    for unit in ['B', 'KB', 'MB', 'GB']:
        if size_bytes < 1024.0:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024.0
    return f"{size_bytes:.2f} TB"

def clean_old_files(directory: Path, days: int = 7) -> int:
    """Pulisce file più vecchi di N giorni"""
    count = 0
    cutoff = datetime.now().timestamp() - (days * 86400)
    
    if directory.exists():
        for file in directory.glob("*"):
            if file.is_file() and file.stat().st_mtime < cutoff:
                file.unlink()
                count += 1
    
    return count

def sanitize_filename(filename: str) -> str:
    """Sanitizza nome file rimuovendo caratteri pericolosi"""
    import re
    # Rimuovi caratteri speciali
    filename = re.sub(r'[^\w\s.-]', '', filename)
    # Limita lunghezza
    name, ext = filename.rsplit('.', 1) if '.' in filename else (filename, '')
    if len(name) > 50:
        name = name[:50]
    return f"{name}.{ext}" if ext else name

def create_response_metadata(
    start_time: float,
    cached: bool = False
) -> Dict[str, Any]:
    """Crea metadata per la risposta"""
    import time
    return {
        "processing_time": round(time.time() - start_time, 3),
        "cached": cached,
        "timestamp": datetime.now().isoformat()
    }