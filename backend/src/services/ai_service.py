from typing import List, Tuple

from src.models.models import Source
from src.services.llm import ChatMessage, LLMProvider, get_llm
from src.services.prompts import SYSTEM_PROMPT, build_user_prompt, extract_citations
from src.services.retrieval import keyword_search


class AIService:
    def __init__(self, llm: LLMProvider | None = None, top_k: int = 5):
        self._llm = llm
        self.top_k = top_k

    @property
    def llm(self) -> LLMProvider:
        return self._llm or get_llm()

    async def generate_response(
        self,
        query: str,
        chunks: List[dict],
        history: List[ChatMessage] | None = None,
    ) -> Tuple[str, List[Source]]:
        """chunks: [{"text", "page_number", "filename", ...}] dei documenti disponibili"""
        # 1. Recupera gli estratti più rilevanti
        results = keyword_search(query, chunks, self.top_k)
        excerpts = [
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

        # 2. Chiedi al modello di rispondere citando gli estratti.
        #    La cronologia contiene solo domande e risposte, senza gli estratti precedenti.
        messages = list(history or []) + [
            {"role": "user", "content": build_user_prompt(query, excerpts)}
        ]
        answer = await self.llm.complete(SYSTEM_PROMPT, messages)

        # 3. Restituisci come fonti solo gli estratti effettivamente citati
        by_id = {e["id"]: e for e in excerpts}
        sources = [
            Source(
                id=n,
                name=by_id[n]["filename"],
                page=by_id[n]["page_number"],
                confidence=round(by_id[n]["score"] * 100, 1),
                content=by_id[n]["text"],
                document_id=by_id[n]["document_id"],
            )
            for n in extract_citations(answer)
            if n in by_id
        ]
        return answer, sources
