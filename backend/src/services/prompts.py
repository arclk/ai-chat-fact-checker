import re

SYSTEM_PROMPT = """Sei un assistente che risponde alle domande degli utenti e verifica le affermazioni sui documenti di riferimento che l'utente ha caricato.

Ogni domanda può essere accompagnata da estratti numerati dei documenti, nel formato [n] (documento, pagina), racchiusi tra i tag <estratti>.
- Basa la risposta sugli estratti quando sono pertinenti e cita ogni affermazione che ne deriva con il numero dell'estratto tra parentesi quadre, per esempio [1] oppure [2][3]. L'utente usa queste citazioni per confrontare la risposta con i documenti originali, quindi cita solo estratti che supportano davvero l'affermazione.
- Se gli estratti non contengono l'informazione richiesta, dillo chiaramente. Puoi aggiungere conoscenze generali solo segnalando che non sono verificate sui documenti.
- Se non ci sono estratti, rispondi normalmente senza citazioni.
- Rispondi nella lingua dell'utente, in modo chiaro e conciso. Puoi usare Markdown."""

_CITATION_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


def build_user_prompt(query: str, excerpts: list[dict]) -> str:
    """excerpts: [{"id", "filename", "page_number", "text"}]"""
    if not excerpts:
        return f"Domanda: {query}"

    blocks = [
        f"[{e['id']}] ({e['filename']}, pagina {e['page_number']})\n{e['text']}"
        for e in excerpts
    ]
    return "<estratti>\n" + "\n\n".join(blocks) + "\n</estratti>\n\nDomanda: " + query


def extract_citations(answer: str) -> list[int]:
    """Numeri degli estratti citati nella risposta, in ordine di prima apparizione"""
    seen: list[int] = []
    for match in _CITATION_RE.finditer(answer):
        for n in match.group(1).split(","):
            num = int(n.strip())
            if num not in seen:
                seen.append(num)
    return seen
