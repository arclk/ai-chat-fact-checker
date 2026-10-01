import logging
from collections.abc import AsyncIterator
from typing import List, Tuple

from src.config import settings
from src.models.models import ImageRef, Source
from src.services import embeddings
from src.services.llm import ChatMessage, LLMProvider, get_llm
from src.services.prompts import (
    SYSTEM_PROMPT,
    build_user_prompt,
    extract_citations,
    extract_image_refs,
    number_images,
    strip_image_refs,
)
from src.services.vector_search import hybrid_search, to_confidence

logger = logging.getLogger(__name__)


class AnswerStream:
    """Risposta del modello mentre viene generata.

    Iterando si ricevono i pezzi di testo; a stream concluso `text` contiene la
    risposta completa, `sources()` gli estratti effettivamente citati e `images()`
    le immagini che il modello ha inserito."""

    def __init__(
        self, deltas: AsyncIterator[str], excerpts: list[dict], images: list[dict] | None = None
    ):
        self._deltas = deltas
        self._parts: list[str] = []
        self.excerpts = excerpts
        # Immagini degli estratti che il modello può inserire, numerate come nel prompt
        self.available_images = [ImageRef(**image) for image in images or []]

    async def __aiter__(self) -> AsyncIterator[str]:
        async for delta in self._deltas:
            self._parts.append(delta)
            yield delta

    @property
    def text(self) -> str:
        return "".join(self._parts).strip()

    def sources(self) -> List[Source]:
        """Solo gli estratti citati nella risposta. La confidenza è il punteggio
        di pertinenza dell'estratto rispetto alla domanda."""
        by_id = {e["id"]: e for e in self.excerpts}
        return [
            Source(
                id=n,
                name=by_id[n]["filename"],
                page=by_id[n]["page_number"],
                confidence=round(to_confidence(by_id[n]["score"]) * 100, 1),
                content=by_id[n]["text"],
                document_id=by_id[n]["document_id"],
            )
            for n in extract_citations(self.text)
            if n in by_id
        ]

    def images(self) -> List[ImageRef]:
        """Le immagini inserite nella risposta, nell'ordine in cui compaiono"""
        by_id = {image.id: image for image in self.available_images}
        return [by_id[n] for n in extract_image_refs(self.text) if n in by_id]


class AIService:
    def __init__(self, llm: LLMProvider | None = None):
        self._llm = llm

    @property
    def llm(self) -> LLMProvider:
        return self._llm or get_llm()

    async def _scores(self, query: str, chunks: List[dict], use_vectors: bool) -> list[float]:
        """Punteggio di pertinenza (ricerca semantica + parole chiave) di ogni chunk"""
        query_vector = None
        if use_vectors:
            try:
                query_vector = await embeddings.embed_query(query)
            except Exception:
                logger.exception("Embedding della query non riuscito, uso solo le parole chiave")
        results = hybrid_search(
            query,
            query_vector,
            chunks,
            top_k=len(chunks),
            semantic_weight=settings.RETRIEVAL_SEMANTIC_WEIGHT,
            min_score=0.0,
        )
        position = {id(chunk): i for i, chunk in enumerate(chunks)}
        scores = [0.0] * len(chunks)
        for result in results:
            scores[position[id(result.chunk)]] = result.score
        return scores

    @staticmethod
    def _with_neighbours(hits: list[int], chunks: List[dict], limit: int) -> set[int]:
        """I chunk trovati più quelli subito dopo e subito prima nello stesso documento:
        una procedura o un ragionamento spesso prosegue nel chunk successivo.
        I vicini dei chunk più pertinenti hanno la precedenza, il successivo prima del precedente."""
        def document(i: int):
            return chunks[i].get("document_id") or chunks[i]["filename"]

        selected = set(hits)
        for i in hits:
            for j in (i + 1, i - 1):
                if len(selected) >= limit:
                    return selected
                if 0 <= j < len(chunks) and document(j) == document(i):
                    selected.add(j)
        return selected

    async def retrieve(
        self, query: str, chunks: List[dict], previous_questions: List[str] | None = None
    ) -> list[dict]:
        """Estratti da dare al modello, numerati da 1 nell'ordine dei documenti.

        chunks deve essere nell'ordine dei documenti (come da get_chunks).
        - Se i documenti sono brevi (fino a RETRIEVAL_FULL_CONTEXT_CHARS caratteri) il
          modello li riceve interi: anche una domanda generica ("quali sono i passi?")
          vede tutta la procedura.
        - Altrimenti si scelgono i RETRIEVAL_TOP_K chunk più pertinenti, sopra
          RETRIEVAL_MIN_SCORE, insieme ai chunk vicini.
        - Le domande di follow-up ("poi?", "non ho capito") da sole non trovano nulla:
          si cerca anche con le domande precedenti e per ogni chunk vale il punteggio migliore."""
        if not chunks:
            return []
        use_vectors = any(c.get("embedding") is not None for c in chunks)
        queries = [query]
        if previous_questions:
            queries.append("\n".join([*previous_questions, query]))

        scores = [0.0] * len(chunks)
        for q in queries:
            scores = [max(a, b) for a, b in zip(scores, await self._scores(q, chunks, use_vectors))]

        if sum(len(c["text"]) for c in chunks) <= settings.RETRIEVAL_FULL_CONTEXT_CHARS:
            selected = set(range(len(chunks)))
        else:
            ranked = sorted(range(len(chunks)), key=lambda i: scores[i], reverse=True)
            hits = [i for i in ranked[: settings.RETRIEVAL_TOP_K] if scores[i] >= settings.RETRIEVAL_MIN_SCORE]
            selected = self._with_neighbours(hits, chunks, limit=3 * settings.RETRIEVAL_TOP_K)

        return [
            {
                "id": n,
                "filename": chunks[i]["filename"],
                "page_number": chunks[i]["page_number"],
                "text": chunks[i]["text"],
                "document_id": chunks[i].get("document_id"),
                "score": scores[i],
            }
            for n, i in enumerate(sorted(selected), 1)
        ]

    async def stream_response(
        self,
        query: str,
        chunks: List[dict],
        history: List[ChatMessage] | None = None,
    ) -> AnswerStream:
        """chunks: [{"text", "page_number", "filename", "embedding", ...}] dei documenti disponibili"""
        # 1. Recupera gli estratti più rilevanti (ricerca semantica + parole chiave),
        #    usando come contesto anche le ultime domande della conversazione
        previous_questions = [m["content"] for m in history or [] if m["role"] == "user"][-3:]
        excerpts = await self.retrieve(query, chunks, previous_questions)

        # 2. Chiedi al modello di rispondere citando gli estratti e inserendo le immagini utili.
        #    La cronologia contiene solo domande e risposte, senza gli estratti precedenti:
        #    i numeri delle immagini valgono solo per questa domanda, quindi li togliamo.
        images = number_images(excerpts)
        past = [
            {"role": m["role"], "content": strip_image_refs(m["content"])}
            if m["role"] == "assistant" else m
            for m in history or []
        ]
        messages = past + [
            {"role": "user", "content": build_user_prompt(query, excerpts, images)}
        ]
        return AnswerStream(self.llm.stream(SYSTEM_PROMPT, messages), excerpts, images)

    async def generate_response(
        self,
        query: str,
        chunks: List[dict],
        history: List[ChatMessage] | None = None,
    ) -> Tuple[str, List[Source], List[ImageRef]]:
        """Come stream_response, ma attende la risposta completa"""
        answer = await self.stream_response(query, chunks, history)
        async for _ in answer:
            pass
        return answer.text, answer.sources(), answer.images()
