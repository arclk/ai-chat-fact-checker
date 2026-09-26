import logging
from collections.abc import AsyncIterator
from typing import List, Tuple

from src.config import settings
from src.models.models import Source
from src.services import embeddings
from src.services.llm import ChatMessage, LLMProvider, get_llm
from src.services.prompts import SYSTEM_PROMPT, build_user_prompt, extract_citations
from src.services.retrieval import ScoredChunk
from src.services.vector_search import hybrid_search, to_confidence

logger = logging.getLogger(__name__)


class AnswerStream:
    """Risposta del modello mentre viene generata.

    Iterando si ricevono i pezzi di testo; a stream concluso `text` contiene la
    risposta completa e `sources()` gli estratti effettivamente citati."""

    def __init__(self, deltas: AsyncIterator[str], excerpts: list[dict]):
        self._deltas = deltas
        self._parts: list[str] = []
        self.excerpts = excerpts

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


class AIService:
    def __init__(self, llm: LLMProvider | None = None):
        self._llm = llm

    @property
    def llm(self) -> LLMProvider:
        return self._llm or get_llm()

    async def _search(self, query: str, chunks: List[dict], use_vectors: bool):
        query_vector = None
        if use_vectors:
            try:
                query_vector = await embeddings.embed_query(query)
            except Exception:
                logger.exception("Embedding della query non riuscito, uso solo le parole chiave")
        return hybrid_search(
            query,
            query_vector,
            chunks,
            top_k=settings.RETRIEVAL_TOP_K,
            semantic_weight=settings.RETRIEVAL_SEMANTIC_WEIGHT,
            min_score=settings.RETRIEVAL_MIN_SCORE,
        )

    async def retrieve(
        self, query: str, chunks: List[dict], previous_question: str | None = None
    ) -> list[dict]:
        """Estratti più pertinenti alla domanda, numerati da 1.

        Le domande di follow-up ("e quanto costa?") da sole non bastano a trovare
        i passaggi giusti: se c'è una domanda precedente cerchiamo anche con
        domanda precedente + attuale e teniamo per ogni chunk il punteggio migliore."""
        use_vectors = any(c.get("embedding") is not None for c in chunks)
        queries = [query]
        if previous_question:
            queries.append(f"{previous_question}\n{query}")

        best: dict[int, ScoredChunk] = {}
        for q in queries:
            for result in await self._search(q, chunks, use_vectors):
                key = id(result.chunk)
                if key not in best or result.score > best[key].score:
                    best[key] = result
        results = sorted(best.values(), key=lambda r: r.score, reverse=True)
        results = results[: settings.RETRIEVAL_TOP_K]
        return [
            {
                "id": i,
                "filename": r.chunk["filename"],
                "page_number": r.chunk["page_number"],
                "text": r.chunk["text"],
                "document_id": r.chunk.get("document_id"),
                "score": r.score,
            }
            for i, r in enumerate(results, 1)
        ]

    async def stream_response(
        self,
        query: str,
        chunks: List[dict],
        history: List[ChatMessage] | None = None,
    ) -> AnswerStream:
        """chunks: [{"text", "page_number", "filename", "embedding", ...}] dei documenti disponibili"""
        # 1. Recupera gli estratti più rilevanti (ricerca semantica + parole chiave)
        previous_question = next(
            (m["content"] for m in reversed(history or []) if m["role"] == "user"), None
        )
        excerpts = await self.retrieve(query, chunks, previous_question)

        # 2. Chiedi al modello di rispondere citando gli estratti.
        #    La cronologia contiene solo domande e risposte, senza gli estratti precedenti.
        messages = list(history or []) + [
            {"role": "user", "content": build_user_prompt(query, excerpts)}
        ]
        return AnswerStream(self.llm.stream(SYSTEM_PROMPT, messages), excerpts)

    async def generate_response(
        self,
        query: str,
        chunks: List[dict],
        history: List[ChatMessage] | None = None,
    ) -> Tuple[str, List[Source]]:
        """Come stream_response, ma attende la risposta completa"""
        answer = await self.stream_response(query, chunks, history)
        async for _ in answer:
            pass
        return answer.text, answer.sources()
