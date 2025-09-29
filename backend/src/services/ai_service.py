import random
from typing import List, Tuple
from src.models.models import Source

class AIService:
    async def generate_response(
        self, 
        query: str, 
        files: List[dict]
    ) -> Tuple[str, List[Source]]:
        
        # Genera fonti mock
        sources = []
        for i, file in enumerate(files[:3], 1):
            sources.append(Source(
                id=i,
                name=file.get("filename", f"Document_{i}.pdf"),
                confidence=round(random.uniform(70, 95), 1),
                content=f"Contenuto rilevante estratto da {file.get('filename', 'documento')}"
            ))
        
        # Risposta mock
        answer = f'Ho analizzato il tuo messaggio: "{query}".'

        if len(sources) == 0:
            answer += " Non sono stati forniti documenti su cui effettuare una verifica."
        else:
            answer += f" Ho trovato fonti rilevanti nei documenti caricati."

        return answer, sources