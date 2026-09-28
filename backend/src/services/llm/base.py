from collections.abc import AsyncIterator
from typing import Literal, Protocol, TypedDict


class ChatMessage(TypedDict):
    role: Literal["user", "assistant"]
    content: str


class LLMError(Exception):
    """Errore del provider LLM con lo status HTTP da restituire al client"""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


class LLMProvider(Protocol):
    name: str

    def stream(self, system: str, messages: list[ChatMessage]) -> AsyncIterator[str]:
        """Testo della risposta del modello, un pezzo alla volta man mano che viene generato"""
        ...

    async def describe_image(self, image: bytes, media_type: str, prompt: str) -> str:
        """Testo generato guardando un'immagine; stringa vuota se non disponibile"""
        ...
