import math
import time

from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.database import get_db
from src.models.db_models import User
from src.services.auth_service import decode_access_token

# tokenUrl abilita il pulsante "Authorize" della documentazione Swagger
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/token")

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


class RateLimiter:
    """Finestra fissa di 60 secondi per chiave (utente o IP), in memoria"""

    def __init__(self, window_seconds: int = 60):
        self.window = window_seconds
        self._hits: dict[str, tuple[float, int]] = {}

    def hit(self, key: str, limit: int) -> None:
        now = time.monotonic()
        # pulizia delle finestre scadute
        expired = [k for k, (start, _) in self._hits.items() if now - start >= self.window]
        for k in expired:
            del self._hits[k]

        start, count = self._hits.get(key, (now, 0))
        if count >= limit:
            retry_after = max(1, math.ceil(self.window - (now - start)))
            raise HTTPException(
                status_code=429,
                detail="Troppe richieste, riprova tra qualche secondo",
                headers={"Retry-After": str(retry_after)},
            )
        self._hits[key] = (start, count + 1)

    def reset(self) -> None:
        self._hits.clear()


query_limiter = RateLimiter()
auth_limiter = RateLimiter()


async def verify_rate_limit(user: User = Depends(get_current_user)) -> User:
    """Limita le richieste di chat per utente"""
    query_limiter.hit(user.id, settings.RATE_LIMIT)
    return user


async def verify_auth_rate_limit(request: Request) -> None:
    """Limita i tentativi di login/registrazione per IP (contro il brute force)"""
    client_ip = request.client.host if request.client else "unknown"
    auth_limiter.hit(client_ip, settings.AUTH_RATE_LIMIT)
