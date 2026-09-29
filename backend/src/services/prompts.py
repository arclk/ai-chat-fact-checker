import re

from src.services.image_markers import MARKER_RE

SYSTEM_PROMPT = """Sei un assistente che risponde alle domande degli utenti e verifica le affermazioni sui documenti di riferimento che l'utente ha caricato.

Ogni domanda può essere accompagnata da estratti numerati dei documenti, nel formato [n] (documento, pagina), racchiusi tra i tag <estratti>.
- Basa la risposta sugli estratti quando sono pertinenti e cita ogni affermazione che ne deriva con il numero dell'estratto tra parentesi quadre, per esempio [1] oppure [2][3]. L'utente usa queste citazioni per confrontare la risposta con i documenti originali, quindi cita solo estratti che supportano davvero l'affermazione.
- Se gli estratti non contengono l'informazione richiesta, dillo chiaramente. Puoi aggiungere conoscenze generali solo segnalando che non sono verificate sui documenti.
- Se non ci sono estratti, rispondi normalmente senza citazioni.
- Gli estratti possono contenere immagini del documento (screenshot, schemi, foto), indicate da un segnaposto come [img:3] seguito dalla descrizione. L'utente vede un'immagine solo se ne scrivi il segnaposto: quando un'immagine lo aiuta a seguire un passaggio o a riconoscere ciò di cui parli, inserisci il segnaposto, identico, subito dopo il passaggio a cui si riferisce. Nelle procedure usa passi numerati, ognuno seguito dalla sua immagine se ce n'è una. Non inserire immagini non pertinenti, non ripetere la stessa immagine e non usare segnaposto che non compaiono negli estratti.
- Rispondi nella lingua dell'utente, in modo chiaro e conciso. Puoi usare Markdown."""

DECORATIVE = "DECORATIVA"

IMAGE_DESCRIPTION_PROMPT = """Questa immagine è stata estratta da un documento PDF. Descrivila per un sistema di ricerca che dovrà ritrovarla e mostrarla all'utente quando gli è utile, per esempio accanto al passaggio di una procedura.

- Di' che cos'è (screenshot di un programma, schema, foto, grafico, tabella, ...) e che cosa mostra.
- Riporta gli elementi chiave visibili: pulsanti, menu, campi, etichette, componenti, valori e il testo leggibile più importante.
- Se il testo della pagina aiuta a capire a che cosa serve l'immagine, indicalo.
- Scrivi 2-4 frasi nella lingua del documento, senza preamboli.
- Se l'immagine è solo decorativa (logo, icona, sfondo, elemento grafico senza informazioni) rispondi soltanto: DECORATIVA"""


def build_image_prompt(page_text: str, max_context: int = 1500) -> str:
    """Istruzioni per descrivere un'immagine, con il testo della pagina come contesto"""
    context = page_text.strip()
    if len(context) > max_context:
        context = context[:max_context].rsplit(" ", 1)[0] + " …"
    if not context:
        return IMAGE_DESCRIPTION_PROMPT
    return f"{IMAGE_DESCRIPTION_PROMPT}\n\n<testo_pagina>\n{context}\n</testo_pagina>"


_CITATION_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


def number_images(excerpts: list[dict]) -> list[dict]:
    """Numera da 1 le immagini presenti negli estratti, nell'ordine in cui compaiono.

    Nel prompt ogni immagine diventa [img:n]: un numero breve che il modello copia
    senza errori, al posto dell'id. La stessa immagine in due estratti (per la
    sovrapposizione dei chunk) ha lo stesso numero."""
    images: dict[str, dict] = {}
    for excerpt in excerpts:
        for match in MARKER_RE.finditer(excerpt["text"]):
            image_id = match.group(1)
            if image_id not in images:
                images[image_id] = {
                    "id": len(images) + 1,
                    "image_id": image_id,
                    "document_id": excerpt.get("document_id"),
                    "filename": excerpt["filename"],
                    "page": excerpt["page_number"],
                    "description": match.group(2),
                }
    return list(images.values())


def render_images(text: str, images: list[dict]) -> str:
    """Sostituisce i segnaposto delle immagini con [img:n] (immagine: descrizione)"""
    numbers = {image["image_id"]: image["id"] for image in images}

    def replace(match: re.Match) -> str:
        number = numbers.get(match.group(1))
        if number is None:
            return ""
        return f"[img:{number}] (immagine: {match.group(2)})"

    return MARKER_RE.sub(replace, text)


def build_user_prompt(query: str, excerpts: list[dict], images: list[dict] | None = None) -> str:
    """excerpts: [{"id", "filename", "page_number", "text"}]; images: da number_images"""
    if not excerpts:
        return f"Domanda: {query}"

    images = images if images is not None else number_images(excerpts)
    blocks = [
        f"[{e['id']}] ({e['filename']}, pagina {e['page_number']})\n{render_images(e['text'], images)}"
        for e in excerpts
    ]
    return "<estratti>\n" + "\n\n".join(blocks) + "\n</estratti>\n\nDomanda: " + query


_IMAGE_REF_RE = re.compile(r"\[img:\s*(\d+)\s*\]", re.I)


def extract_image_refs(answer: str) -> list[int]:
    """Numeri delle immagini inserite nella risposta, in ordine di prima apparizione"""
    return list(dict.fromkeys(int(n) for n in _IMAGE_REF_RE.findall(answer)))


def strip_image_refs(text: str) -> str:
    """Toglie i riferimenti alle immagini: in un'altra domanda i numeri non valgono più"""
    return re.sub(r"[ \t]*" + _IMAGE_REF_RE.pattern, "", text, flags=re.I)


def extract_citations(answer: str) -> list[int]:
    """Numeri degli estratti citati nella risposta, in ordine di prima apparizione"""
    seen: list[int] = []
    for match in _CITATION_RE.finditer(answer):
        for n in match.group(1).split(","):
            num = int(n.strip())
            if num not in seen:
                seen.append(num)
    return seen
