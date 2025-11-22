from collections import defaultdict

from src.services.llm import ChatMessage


class HistoryService:
    """Cronologia delle conversazioni in memoria, per sessione"""

    def __init__(self, max_messages: int = 20):
        self.max_messages = max_messages
        self._store: dict[str, list[ChatMessage]] = defaultdict(list)

    def get(self, session_id: str) -> list[ChatMessage]:
        # Solo gli ultimi messaggi, iniziando sempre da un messaggio utente
        messages = self._store.get(session_id, [])[-self.max_messages:]
        while messages and messages[0]["role"] != "user":
            messages = messages[1:]
        return list(messages)

    def append(self, session_id: str, question: str, answer: str) -> None:
        self._store[session_id].append({"role": "user", "content": question})
        self._store[session_id].append({"role": "assistant", "content": answer})

    def count(self, session_id: str) -> int:
        return len(self._store.get(session_id, []))

    def clear(self, session_id: str) -> None:
        self._store.pop(session_id, None)


history_service = HistoryService()
