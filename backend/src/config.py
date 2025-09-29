import os
from pathlib import Path

class Settings:
    # App
    APP_NAME = "AI Chat Fact Checker Backend"
    DEBUG = os.getenv("DEBUG", "False").lower() == "true"
    
    # Files
    UPLOAD_DIR = Path("uploads")
    MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
    ALLOWED_EXTENSIONS = {".pdf"}
    
    # Cache
    CACHE_TTL = 3600  # 1 hour
    
    # Rate limiting
    RATE_LIMIT = 60  # requests per minute
    
    # Create directories
    UPLOAD_DIR.mkdir(exist_ok=True)

settings = Settings()