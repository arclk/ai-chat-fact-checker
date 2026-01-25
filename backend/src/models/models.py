from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class Source(BaseModel):
    id: int
    name: str
    confidence: float
    content: str
    page: Optional[int] = None
    document_id: Optional[str] = None


class QueryRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    session_id: Optional[str] = None
    # Documenti della libreria da usare; vuoto = tutta la libreria
    document_ids: List[str] = []


class QueryResponse(BaseModel):
    answer: str
    sources: List[Source]
    session_id: str
    cached: bool = False


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    filename: str
    size: int
    page_count: int
    chunk_count: int = 0
    created_at: datetime
