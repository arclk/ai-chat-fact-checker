import logging
from collections.abc import AsyncIterator
from typing import List, Tuple

from src.config import settings
from src.models.models import ImageRef, Source
from src.services.image_markers import searchable_text
from src.services.llm import ChatMessage, LLMProvider, complete, get_llm
from src.services.prompts import (
    ROUTING_PROMPT,
    SYSTEM_PROMPT,
    build_routing_request,
    build_user_prompt,
    build_wiki_index,
    extract_citations,
    extract_image_refs,
    number_images,
    parse_json_object,
    strip_image_refs,
)
from src.services.retrieval import keyword_scores, to_confidence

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
        """Solo gli estratti citati nella risposta. Per quelli trovati con il wiki si
        indica l'argomento; per gli altri la pertinenza rispetto alla domanda."""
        by_id = {e["id"]: e for e in self.excerpts}
        return [
            Source(
                id=n,
                name=by_id[n]["filename"],
                page=by_id[n]["page_number"],
                topic=by_id[n].get("topic"),
                confidence=None if by_id[n].get("topic")
                else round(to_confidence(by_id[n]["score"]) * 100, 1),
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

    @staticmethod
    def _keyword_scores(query: str, chunks: List[dict], history: List[ChatMessage]) -> list[float]:
        """Punteggio BM25 di ogni chunk. Le domande di follow-up ("poi?", "non ho capito")
        da sole non trovano nulla: si cerca anche insieme alle ultime domande e per ogni
        chunk vale il punteggio migliore."""
        texts = [searchable_text(c["text"]) for c in chunks]
        scores = keyword_scores(query, texts)
        previous = [m["content"] for m in history if m["role"] == "user"][-3:]
        if previous:
            combined = keyword_scores("\n".join([*previous, query]), texts)
            scores = [max(a, b) for a, b in zip(scores, combined)]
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

    def _keyword_selection(self, scores: list[float], candidates: list[int], chunks: List[dict]) -> set[int]:
        """I RETRIEVAL_TOP_K chunk più pertinenti tra i candidati, con i loro vicini"""
        ranked = sorted(candidates, key=lambda i: scores[i], reverse=True)
        hits = [i for i in ranked[: settings.RETRIEVAL_TOP_K] if scores[i] >= settings.RETRIEVAL_MIN_SCORE]
        return self._with_neighbours(hits, chunks, limit=3 * settings.RETRIEVAL_TOP_K)

    async def _choose_topics(
        self, query: str, history: List[ChatMessage], wikis: list[dict]
    ) -> list[tuple[str, dict]]:
        """Gli argomenti dei wiki che il modello sceglie per la domanda: [(document_id, argomento)]"""
        index, topics = build_wiki_index(wikis)
        system = ROUTING_PROMPT.format(max_topics=settings.WIKI_MAX_TOPICS, index=index)
        text = await complete(
            self.llm,
            system,
            [{"role": "user", "content": build_routing_request(query, history)}],
            model=settings.WIKI_ROUTING_MODEL,
            effort=settings.WIKI_ROUTING_EFFORT,
        )
        chosen: list[tuple[str, dict]] = []
        for topic_id in parse_json_object(text).get("argomenti") or []:
            topic = topics.get(str(topic_id).strip())
            if topic and topic not in chosen:
                chosen.append(topic)
        return chosen[: settings.WIKI_MAX_TOPICS]

    async def retrieve(
        self,
        query: str,
        chunks: List[dict],
        history: List[ChatMessage] | None = None,
        wikis: list[dict] | None = None,
    ) -> list[dict]:
        """Estratti da dare al modello, numerati da 1 nell'ordine dei documenti.

        chunks: [{"document_id", "chunk_index", "filename", "page_number", "text"}]
        nell'ordine dei documenti; wikis: i wiki pronti (document_service.get_wikis).
        - Se i documenti sono brevi (fino a RETRIEVAL_FULL_CONTEXT_CHARS caratteri) il
          modello li riceve interi.
        - Per i documenti con il wiki il modello sceglie gli argomenti dall'indice, alla
          luce della conversazione, e passano i chunk di quegli argomenti.
        - Per gli altri (modalità demo, wiki non ancora pronto) si usa la ricerca per
          parole chiave con i chunk vicini; anche se la scelta degli argomenti fallisce."""
        history = history or []
        if not chunks:
            return []
        scores = self._keyword_scores(query, chunks, history)
        topic_of: dict[int, str] = {}

        if sum(len(c["text"]) for c in chunks) <= settings.RETRIEVAL_FULL_CONTEXT_CHARS:
            selected = set(range(len(chunks)))
        else:
            selected: set[int] = set()
            present = {c.get("document_id") for c in chunks}
            wikis = [w for w in wikis or [] if w["document_id"] in present]
            routed: set[str] = set()
            if wikis and not self.llm.offline:
                try:
                    chosen = await self._choose_topics(query, history, wikis)
                except Exception:
                    logger.exception("Scelta degli argomenti non riuscita, uso la ricerca per parole chiave")
                else:
                    routed = {w["document_id"] for w in wikis}
                    position = {(c.get("document_id"), c.get("chunk_index")): i for i, c in enumerate(chunks)}
                    budget = settings.WIKI_MAX_CONTEXT_CHARS
                    for document_id, topic in chosen:
                        indexes = [position[(document_id, n)] for n in topic["chunk"] if (document_id, n) in position]
                        new = [i for i in indexes if i not in selected]
                        size = sum(len(chunks[i]["text"]) for i in new)
                        if selected and size > budget:
                            break  # il primo argomento entra sempre, gli altri finché c'è spazio
                        selected.update(new)
                        budget -= size
                        for i in indexes:
                            topic_of.setdefault(i, topic["titolo"])
            others = [i for i, c in enumerate(chunks) if c.get("document_id") not in routed]
            if others:
                selected |= self._keyword_selection(scores, others, chunks)

        return [
            {
                "id": n,
                "filename": chunks[i]["filename"],
                "page_number": chunks[i]["page_number"],
                "text": chunks[i]["text"],
                "document_id": chunks[i].get("document_id"),
                "score": scores[i],
                "topic": topic_of.get(i),
            }
            for n, i in enumerate(sorted(selected), 1)
        ]

    async def stream_response(
        self,
        query: str,
        chunks: List[dict],
        history: List[ChatMessage] | None = None,
        wikis: list[dict] | None = None,
    ) -> AnswerStream:
        """chunks e wikis dei documenti disponibili, come per retrieve"""
        # 1. Recupera gli estratti utili alla domanda, nel contesto della conversazione
        excerpts = await self.retrieve(query, chunks, history, wikis)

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
        wikis: list[dict] | None = None,
    ) -> Tuple[str, List[Source], List[ImageRef]]:
        """Come stream_response, ma attende la risposta completa"""
        answer = await self.stream_response(query, chunks, history, wikis)
        async for _ in answer:
            pass
        return answer.text, answer.sources(), answer.images()
