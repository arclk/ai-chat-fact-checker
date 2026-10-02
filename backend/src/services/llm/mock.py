import asyncio
import re
from collections.abc import AsyncIterator

from src.services.llm.base import ChatMessage
from src.services.retrieval import tokenize

_EXCERPT_RE = re.compile(r"^\[(\d+)\] \((.+?)\)\n(.+?)(?=\n\n\[\d+\] \(|\n</estratti>)", re.S | re.M)
# Fine frase: punteggiatura seguita da maiuscola, senza tagliare abbreviazioni come "Art."
_SENTENCE_END_RE = re.compile(r"(?<!\bArt)(?<!\bart)(?<!\bpag)(?<!\bn)(?<=[.!?])\s+(?=[A-ZÀ-Ý])")

# Immagine in un estratto del prompt: "[img:2] (immagine: descrizione)" su una riga
_IMAGE_LINE_RE = re.compile(r"\[img:(\d+)\] \(immagine: [^\n]*\)")
# Parola con gli spazi che la seguono: unendo i pezzi si riottiene il testo
_WORD_RE = re.compile(r"\s*\S+\s*")

DEMO_NOTE = (
    "_(Modalità demo: risposta composta dalle frasi degli estratti, senza un modello. "
    "Per usare Claude configura ANTHROPIC_API_KEY oppure, in locale, LLM_PROVIDER=claude-cli.)_"
)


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
    offline = True
    # Pausa tra una parola e l'altra, per vedere lo streaming anche in modalità demo
    delay = 0.02

    async def stream(
        self,
        system: str,
        messages: list[ChatMessage],
        model: str | None = None,
        effort: str | None = None,
    ) -> AsyncIterator[str]:
        for piece in _WORD_RE.findall(self.answer(messages)):
            if self.delay:
                await asyncio.sleep(self.delay)
            yield piece

    async def describe_image(self, image: bytes, media_type: str, prompt: str) -> str:
        # Senza modello non sappiamo cosa mostra: l'immagine avrà una descrizione generica
        return ""

    def answer(self, messages: list[ChatMessage]) -> str:
        prompt = messages[-1]["content"]
        excerpts = _EXCERPT_RE.findall(prompt)
        question = prompt.rsplit("Domanda:", 1)[-1].strip()

        if not excerpts:
            return (
                f'Ho ricevuto la tua domanda: "{question}". '
                f"Non ci sono documenti pertinenti su cui verificare la risposta.\n\n{DEMO_NOTE}"
            )

        lines = []
        for number, _ref, text in excerpts[:3]:
            # la frase più pertinente dell'estratto, seguita dalla sua prima immagine
            images = _IMAGE_LINE_RE.findall(text)
            plain = _IMAGE_LINE_RE.sub("", text)
            sentence = _best_sentence(plain, question) if plain.strip() else "Vedi l'immagine del documento."
            line = f"- {sentence} [{number}]"
            if images:
                line += f" [img:{images[0]}]"
            lines.append(line)
        return "Secondo i documenti forniti:\n\n" + "\n".join(lines) + f"\n\n{DEMO_NOTE}"
