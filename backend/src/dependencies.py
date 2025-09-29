from typing import Optional
from fastapi import Header, HTTPException, Request
from datetime import datetime, timedelta

from src.config import settings

# Rate limiting storage
rate_limit_storage = {}

async def verify_rate_limit(request: Request):
    client_ip = request.client.host
    now = datetime.now()
    
    # Pulisci entries vecchie
    expired = [
        ip for ip, data in rate_limit_storage.items()
        if data["reset_time"] < now
    ]
    for ip in expired:
        del rate_limit_storage[ip]
    
    # Controlla rate limit
    if client_ip in rate_limit_storage:
        data = rate_limit_storage[client_ip]
        if data["count"] >= settings.RATE_LIMIT:
            raise HTTPException(429, "Rate limit exceeded")
        data["count"] += 1
    else:
        rate_limit_storage[client_ip] = {
            "count": 1,
            "reset_time": now + timedelta(minutes=1)
        }
    
    return True
