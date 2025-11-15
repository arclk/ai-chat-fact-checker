import re

from src.services.llm.base import ChatMessage

_EXCERPT_RE = re.compile(r"^\[(\d+)\] \((.+?)\)\n(.+?)(?=\n\n\[\d+\] \(|\n</estratti>)", re.S | re.M)


class MockProvider:
    """Provider offline: costruisce una risposta dagli estratti forniti.
    Usato quando non è configurata una API key e nei test."""

    name = "mock"

    async def complete(self, system: str, messages: list[ChatMessage]) -> str:
        prompt = messages[-1]["content"]
        excerpts = _EXCERPT_RE.findall(prompt)
        question = prompt.rsplit("Domanda:", 1)[-1].strip()

        if not excerpts:
            return (
                f'Ho ricevuto la tua domanda: "{question}". '
                "Non ci sono documenti pertinenti su cui verificare la risposta. "
                "_(Modalità demo: configura ANTHROPIC_API_KEY per usare Claude.)_"
            )

        parts = []
        for number, _ref, text in excerpts[:3]:
            first_sentence = re.split(r"(?<=[.!?])\s", text.strip(), maxsplit=1)[0]
            parts.append(f"{first_sentence} [{number}]")
        return (
            "Secondo i documenti forniti: " + " ".join(parts)
            + "\n\n_(Modalità demo: configura ANTHROPIC_API_KEY per usare Claude.)_"
        )
