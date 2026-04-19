import logging
import secrets
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import bcrypt
import jwt

from src.config import settings

logger = logging.getLogger(__name__)


@lru_cache
def _secret_from_file() -> str:
    path = settings.DATA_DIR / ".jwt_secret"
    if path.exists():
        return path.read_text().strip()
    path.parent.mkdir(parents=True, exist_ok=True)
    secret = secrets.token_urlsafe(48)
    path.write_text(secret)
    path.chmod(0o600)
    logger.warning("JWT_SECRET non configurato: generato un segreto in %s", path)
    return secret


def jwt_secret() -> str:
    return settings.JWT_SECRET or _secret_from_file()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(settings.BCRYPT_ROUNDS)).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), password_hash.encode())
    except ValueError:
        return False


def create_access_token(user_id: str) -> tuple[str, int]:
    """Restituisce il token JWT e la sua durata in secondi"""
    expires_in = settings.JWT_EXPIRE_MINUTES * 60
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_id,
        "iat": now,
        "exp": now + timedelta(seconds=expires_in),
    }
    token = jwt.encode(payload, jwt_secret(), algorithm=settings.JWT_ALGORITHM)
    return token, expires_in


def decode_access_token(token: str) -> str | None:
    """User id contenuto nel token, None se non valido o scaduto"""
    try:
        payload = jwt.decode(
            token,
            jwt_secret(),
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["sub", "exp"]},
        )
    except jwt.PyJWTError:
        return None
    return payload.get("sub")
