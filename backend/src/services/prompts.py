import json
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


# ============= Wiki dei documenti =============
# Al caricamento Claude scrive un indice degli argomenti di ogni documento, con i
# chunk originali che li coprono. A ogni domanda sceglie gli argomenti pertinenti e
# il modello che risponde riceve il testo originale di quei chunk.

WIKI_OUTLINE_PROMPT = """Ricevi l'inizio di ogni pagina di un documento, per preparare il suo indice.

- Scrivi un riassunto del documento in 2-3 frasi: che cos'è, a che cosa serve e che cosa copre.
- Se il documento ripete gli stessi contenuti in più lingue (per esempio un manuale tradotto), indica solo le pagine della versione da indicizzare: quella in italiano se c'è, altrimenti la lingua principale. Altrimenti indica tutte le pagine.
- Escludi solo le pagine senza contenuti (bianche o con il solo numero di pagina).

Rispondi solo con un oggetto JSON in questa forma, dove "pagine" è un elenco di intervalli [prima, ultima]:
{"riassunto": "...", "lingue": ["it"], "pagine": [[1, 12]]}"""

WIKI_TOPICS_PROMPT = """Costruisci una parte del wiki di un documento: l'indice che un assistente userà per ritrovare le informazioni quando risponde alle domande degli utenti. Il testo è diviso in chunk numerati, nel formato [c12] (pagina 5); le immagini compaiono come "Immagine: descrizione".

Crea una voce per ogni informazione che un utente potrebbe cercare: procedure, problemi e soluzioni, avvertenze, impostazioni, dati tecnici, concetti. Per ogni voce:
- "titolo": breve e specifico, per esempio "Pulizia dell'interno" e non "Manutenzione".
- "riassunto": 1-2 frasi su che cosa dice il documento, con i dettagli che servono a riconoscerla (valori, nomi di comandi e pulsanti, condizioni).
- "parole_chiave": le parole che un utente userebbe, compresi i sinonimi di quelle del documento (per esempio "spegnere" se il testo dice "arresto").
- "domande": 2-3 domande come le farebbe un utente.
- "chunk": i numeri di tutti i chunk che servono per rispondere; una procedura divisa su più chunk li elenca tutti.

Copri tutto il testo: ogni chunk con contenuti utili deve comparire in almeno una voce. Scrivi nella lingua del testo.

Rispondi solo con un oggetto JSON in questa forma:
{"argomenti": [{"titolo": "...", "riassunto": "...", "parole_chiave": ["..."], "domande": ["..."], "chunk": [12, 13]}]}"""

ROUTING_PROMPT = """Sei il bibliotecario di un assistente che risponde alle domande sui documenti dell'utente. Ricevi l'indice degli argomenti dei documenti e una conversazione, e scegli gli argomenti che contengono le informazioni per rispondere all'ultima domanda.

- Interpreta la domanda alla luce della conversazione: "poi?", "non ho capito" o "e se...?" si riferiscono all'argomento di cui si sta parlando.
- Scegli tutti gli argomenti necessari, dal più importante, al massimo {max_topics}. Per una domanda generale su un documento scegli quelli che ne danno una panoramica.
- Se la domanda non riguarda i documenti (un saluto, una domanda generica) o nessun argomento è pertinente, non sceglierne nessuno.

Rispondi solo con un oggetto JSON in questa forma: {{"argomenti": ["A3", "A12"]}}

<indice>
{index}
</indice>"""


def parse_json_object(text: str) -> dict:
    """Il primo oggetto JSON nel testo, anche se il modello lo racchiude tra ```json e ```"""
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("la risposta non contiene un oggetto JSON")
    value = json.loads(text[start : end + 1])
    if not isinstance(value, dict):
        raise ValueError("la risposta non è un oggetto JSON")
    return value


def build_outline_prompt(filename: str, page_starts: list[tuple[int, str]]) -> str:
    pages = "\n".join(f"[pagina {number}] {text}" for number, text in page_starts)
    return f"Documento: {filename}\n\n<pagine>\n{pages}\n</pagine>"


def build_topics_prompt(filename: str, chunks: list[dict]) -> str:
    """chunks: [{"index", "page_number", "text"}] con il testo già leggibile"""
    first, last = chunks[0]["page_number"], chunks[-1]["page_number"]
    body = "\n\n".join(f"[c{c['index']}] (pagina {c['page_number']})\n{c['text']}" for c in chunks)
    return f"Documento: {filename}, pagine {first}-{last}\n\n<documento>\n{body}\n</documento>"


def build_wiki_index(documents: list[dict]) -> tuple[str, dict[str, tuple[str, dict]]]:
    """Indice degli argomenti dei documenti per il bibliotecario.

    documents: [{"document_id", "filename", "wiki"}]. Restituisce il testo dell'indice
    e la mappa id argomento ("A1", ...) -> (document_id, argomento). Gli id dipendono
    solo dai documenti, così per la stessa libreria l'indice è identico e va in cache."""
    lines: list[str] = []
    topics: dict[str, tuple[str, dict]] = {}
    for document in documents:
        wiki = document["wiki"]
        lines.append(f'<documento nome="{document["filename"]}">')
        if wiki.get("riassunto"):
            lines.append(f"Riassunto: {wiki['riassunto']}")
        for topic in wiki.get("argomenti", []):
            topic_id = f"A{len(topics) + 1}"
            topics[topic_id] = (document["document_id"], topic)
            details = [topic.get("riassunto", "")]
            if topic.get("parole_chiave"):
                details.append("parole chiave: " + ", ".join(topic["parole_chiave"]))
            if topic.get("domande"):
                details.append("domande: " + " ".join(topic["domande"]))
            lines.append(f"{topic_id}. {topic['titolo']}: " + " | ".join(d for d in details if d))
        lines.append("</documento>")
    return "\n".join(lines), topics


def build_routing_request(query: str, history: list[dict], max_messages: int = 6) -> str:
    """La conversazione recente (risposte accorciate) e la domanda da instradare"""
    turns = []
    for message in history[-max_messages:]:
        content = strip_image_refs(message["content"])
        if message["role"] == "assistant" and len(content) > 400:
            content = content[:400].rsplit(" ", 1)[0] + " …"
        turns.append(f"{'Utente' if message['role'] == 'user' else 'Assistente'}: {content}")
    conversation = f"<conversazione>\n{chr(10).join(turns)}\n</conversazione>\n\n" if turns else ""
    return f"{conversation}Domanda: {query}"
