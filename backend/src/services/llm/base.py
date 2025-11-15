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

    async def complete(self, system: str, messages: list[ChatMessage]) -> str:
        """Restituisce il testo della risposta del modello"""
        ...
