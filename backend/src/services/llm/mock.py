import re

from src.services.llm.base import ChatMessage
from src.services.retrieval import tokenize

_EXCERPT_RE = re.compile(r"^\[(\d+)\] \((.+?)\)\n(.+?)(?=\n\n\[\d+\] \(|\n</estratti>)", re.S | re.M)
# Fine frase: punteggiatura seguita da maiuscola, senza tagliare abbreviazioni come "Art."
_SENTENCE_END_RE = re.compile(r"(?<!\bArt)(?<!\bart)(?<!\bpag)(?<!\bn)(?<=[.!?])\s+(?=[A-ZÀ-Ý])")

DEMO_NOTE = "_(Modalità demo: configura ANTHROPIC_API_KEY per usare Claude.)_"


def _sentences(text: str) -> list[str]:
    sentences = []
    for line in text.splitlines():
        sentences.extend(s.strip() for s in _SENTENCE_END_RE.split(line) if s.strip())
    return sentences


def _best_sentence(text: str, question: str) -> str:
    """Frase dell'estratto con più parole in comune con la domanda"""
    q_terms = set(tokenize(question))
    sentences = _sentences(text) or [text.strip()]
    return max(sentences, key=lambda s: len(q_terms & set(tokenize(s))))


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
                f"Non ci sono documenti pertinenti su cui verificare la risposta.\n\n{DEMO_NOTE}"
            )

        lines = [f"- {_best_sentence(text, question)} [{number}]" for number, _ref, text in excerpts[:3]]
        return "Secondo i documenti forniti:\n\n" + "\n".join(lines) + f"\n\n{DEMO_NOTE}"
