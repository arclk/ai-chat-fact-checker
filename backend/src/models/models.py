from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class Source(BaseModel):
    id: int
    name: str
    content: str
    page: Optional[int] = None
    document_id: Optional[str] = None
    # Pertinenza in percentuale (ricerca per parole chiave) oppure, per gli estratti
    # scelti con il wiki del documento, l'argomento a cui appartengono
    confidence: Optional[float] = None
    topic: Optional[str] = None


class ImageRef(BaseModel):
    """Immagine di un documento inserita nella risposta con il segnaposto [img:id]"""

    id: int
    image_id: str
    document_id: Optional[str] = None
    filename: str
    page: Optional[int] = None
    description: str


class QueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    # Se assente viene creata una nuova conversazione
    conversation_id: Optional[str] = None
    # Documenti della libreria da usare (salvati sulla conversazione).
    # None = usa la selezione salvata; lista vuota = tutta la libreria
    document_ids: Optional[List[str]] = None


class QueryResponse(BaseModel):
    answer: str
    sources: List[Source]
    images: List[ImageRef] = []
    conversation_id: str
    message_id: str
    cached: bool = False


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    role: str
    content: str
    sources: List[Source] = []
    images: List[ImageRef] = []
    cached: bool = False
    created_at: datetime

    @field_validator("sources", "images", mode="before")
    @classmethod
    def _none_to_empty(cls, value):
        return value or []


class ConversationOut(BaseModel):
    id: str
    title: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    message_count: int = 0


class ConversationDetail(ConversationOut):
    messages: List[MessageOut] = []
    document_ids: List[str] = []


class ConversationCreate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)
    document_ids: List[str] = []


class ConversationUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    document_ids: Optional[List[str]] = None


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str
    size: int
    page_count: int
    chunk_count: int = 0
    image_count: int = 0
    # Stato del wiki: ready, pending (in preparazione), failed,
    # keywords (nessun modello disponibile: solo ricerca per parole chiave)
    index_status: str = "keywords"
    created_at: datetime


class WikiTopicOut(BaseModel):
    title: str
    summary: str = ""
    keywords: List[str] = []
    questions: List[str] = []
    pages: List[int] = []


class DocumentWikiOut(BaseModel):
    """Il wiki di un documento: l'indice degli argomenti scritto dal modello"""

    status: str  # come DocumentOut.index_status
    summary: Optional[str] = None
    languages: List[str] = []
    topics: List[WikiTopicOut] = []


class UserCredentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def _normalize_email(cls, value: str) -> str:
        return value.strip().lower()

    @field_validator("password")
    @classmethod
    def _bcrypt_limit(cls, value: str) -> str:
        # bcrypt considera al massimo 72 byte
        if len(value.encode()) > 72:
            raise ValueError("La password è troppo lunga")
        return value


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut
