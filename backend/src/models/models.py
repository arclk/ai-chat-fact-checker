from pydantic import BaseModel
from typing import List, Optional
from datetime import datetime

class Source(BaseModel):
    id: int
    name: str
    confidence: float
    content: str
    page: Optional[int] = None

class QueryRequest(BaseModel):
    query: str
    session_id: Optional[str] = None

class QueryResponse(BaseModel):
    answer: str
    sources: List[Source]
    session_id: str
    cached: bool = False

class UploadResponse(BaseModel):
    filename: str
    size: int
    file_id: str