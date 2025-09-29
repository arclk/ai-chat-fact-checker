import hashlib
import json
from typing import Dict, Optional
from datetime import datetime, timedelta

class CacheService:
    def __init__(self):
        self.cache: Dict[str, dict] = {}
    
    async def initialize(self):
        self.cache = {}
    
    async def cleanup(self):
        now = datetime.now()
        expired = [
            k for k, v in self.cache.items() 
            if v.get("expires", now) < now
        ]
        for key in expired:
            del self.cache[key]
    
    def generate_key(self, session_id: str, query: str, files: list) -> str:
        content = session_id + query + "".join([f.get("filename", "") for f in files])
        return hashlib.md5(content.encode()).hexdigest()
    
    async def get(self, key: str) -> Optional[dict]:
        if key in self.cache:
            if self.cache[key]["expires"] > datetime.now():
                return self.cache[key]["data"]
            del self.cache[key]
        return None
    
    async def set(self, key: str, value: dict, ttl: int = 3600):
        self.cache[key] = {
            "data": value,
            "expires": datetime.now() + timedelta(seconds=ttl)
        }

# Singleton
cache_manager = CacheService()