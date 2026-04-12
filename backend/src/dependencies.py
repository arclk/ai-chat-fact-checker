from datetime import datetime, timedelta

from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.database import get_db
from src.models.db_models import User
from src.services.auth_service import decode_access_token

# tokenUrl abilita il pulsante "Authorize" della documentazione Swagger
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/token")

# Rate limiting storage
rate_limit_storage = {}


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    credentials_error = HTTPException(
        status_code=401,
        detail="Sessione scaduta o non valida, effettua di nuovo l'accesso",
        headers={"WWW-Authenticate": "Bearer"},
    )
    user_id = decode_access_token(token)
    if user_id is None:
        raise credentials_error
    user = await db.get(User, user_id)
    if user is None:
        raise credentials_error
    return user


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
