from typing import List, Tuple

from src.models.models import Source
from src.services.retrieval import keyword_search


class AIService:
    def __init__(self, top_k: int = 3):
        self.top_k = top_k

    def _collect_chunks(self, files: List[dict]) -> list[dict]:
        chunks = []
        for file in files:
            for chunk in file.get("chunks", []):
                chunks.append({
                    "text": chunk.text,
                    "page_number": chunk.page_number,
                    "filename": file["filename"],
                })
        return chunks

    async def generate_response(
        self,
        query: str,
        files: List[dict]
    ) -> Tuple[str, List[Source]]:
        results = keyword_search(query, self._collect_chunks(files), self.top_k)

        sources = [
            Source(
                id=i,
                name=r.chunk["filename"],
                page=r.chunk["page_number"],
                confidence=round(r.score * 100, 1),
                content=r.chunk["text"],
            )
            for i, r in enumerate(results, 1)
        ]

        # Risposta mock (l'integrazione con un LLM reale arriverà in seguito)
        answer = f'Ho analizzato il tuo messaggio: "{query}".'
        if not files:
            answer += " Non sono stati forniti documenti su cui effettuare una verifica."
        elif not sources:
            answer += " Nei documenti forniti non ho trovato passaggi pertinenti."
        else:
            answer += f" Ho trovato {len(sources)} passaggi rilevanti nei documenti caricati."

        return answer, sources
