import hashlib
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

    def generate_key(
        self, session_id: str, query: str, document_ids: list[str], variant: str = ""
    ) -> str:
        """variant distingue risposte date con informazioni diverse sugli stessi
        documenti (per esempio prima e dopo che il loro wiki è pronto)"""
        # Prefisso con la sessione così da poter invalidare tutte le sue chiavi
        docs_part = "|".join(sorted(document_ids))
        digest = hashlib.md5(f"{query.strip()}\x00{docs_part}\x00{variant}".encode()).hexdigest()
        return f"{session_id}:{digest}"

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

    def clear_session(self, session_id: str) -> int:
        prefix = f"{session_id}:"
        keys = [k for k in self.cache if k.startswith(prefix)]
        for key in keys:
            del self.cache[key]
        return len(keys)


# Singleton
cache_manager = CacheService()
