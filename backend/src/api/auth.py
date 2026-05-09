from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database import get_db
from src.dependencies import get_current_user, verify_auth_rate_limit
from src.models.db_models import User
from src.models.models import TokenResponse, UserCredentials, UserOut
from src.services.auth_service import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])
limited = [Depends(verify_auth_rate_limit)]

# Hash fittizio per uniformare i tempi di risposta quando l'utente non esiste
_DUMMY_HASH = hash_password("password-fittizia")


def _token_response(user: User) -> TokenResponse:
    token, expires_in = create_access_token(user.id)
    return TokenResponse(access_token=token, expires_in=expires_in, user=UserOut.model_validate(user))


async def _authenticate(db: AsyncSession, email: str, password: str) -> User:
    user = await db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None:
        verify_password(password, _DUMMY_HASH)
        raise HTTPException(401, "Email o password non corretti")
    if not verify_password(password, user.password_hash):
        raise HTTPException(401, "Email o password non corretti")
    return user


@router.post("/register", response_model=TokenResponse, status_code=201, dependencies=limited)
async def register(credentials: UserCredentials, db: AsyncSession = Depends(get_db)):
    existing = await db.scalar(select(User.id).where(User.email == credentials.email))
    if existing:
        raise HTTPException(409, "Esiste già un account con questa email")

    user = User(email=credentials.email, password_hash=hash_password(credentials.password))
    db.add(user)
    await db.commit()
    return _token_response(user)


@router.post("/login", response_model=TokenResponse, dependencies=limited)
async def login(credentials: UserCredentials, db: AsyncSession = Depends(get_db)):
    return _token_response(await _authenticate(db, credentials.email, credentials.password))


@router.post("/token", response_model=TokenResponse, include_in_schema=False, dependencies=limited)
async def token(form: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(get_db)):
    """Login in formato OAuth2 (form) usato dalla documentazione Swagger"""
    return _token_response(await _authenticate(db, form.username, form.password))


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)):
    return user
