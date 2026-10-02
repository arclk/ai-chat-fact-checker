"""Wiki dei documenti: l'indice degli argomenti che Claude scrive al caricamento.

Ogni argomento (una procedura, un problema con la sua soluzione, un'avvertenza, ...)
ha titolo, riassunto, parole chiave, domande tipiche e i chunk originali che lo
coprono. A ogni domanda il modello sceglie gli argomenti dall'indice (vedi
ai_service) e chi risponde legge il testo originale di quei chunk: il wiki serve a
trovare le informazioni, le fonti restano il documento."""

import asyncio
import logging

from sqlalchemy import or_, select

from src.config import settings
from src.models.db_models import Document, DocumentChunk
from src.services.image_markers import searchable_text
from src.services.llm import LLMProvider, complete, get_llm
from src.services.prompts import (
    WIKI_OUTLINE_PROMPT,
    WIKI_TOPICS_PROMPT,
    build_outline_prompt,
    build_topics_prompt,
    parse_json_object,
)

logger = logging.getLogger(__name__)

PAGE_START_CHARS = 300  # inizio di ogni pagina mostrato per la panoramica

_task: asyncio.Task | None = None
_rerun = False  # richiesto un altro giro mentre il ciclo era già in corso


def _pages_to_index(outline: dict, available: set[int]) -> set[int]:
    pages: set[int] = set()
    for interval in outline.get("pagine") or []:
        try:
            first, last = int(interval[0]), int(interval[-1])
        except (TypeError, ValueError, IndexError):
            continue
        pages.update(range(first, last + 1))
    pages &= available
    return pages or available


def _split(chunks: list[dict], max_chars: int) -> list[list[dict]]:
    parts: list[list[dict]] = [[]]
    size = 0
    for chunk in chunks:
        if parts[-1] and size + len(chunk["text"]) > max_chars:
            parts.append([])
            size = 0
        parts[-1].append(chunk)
        size += len(chunk["text"])
    return [part for part in parts if part]


def _clean_topic(topic: dict, valid_chunks: set[int]) -> dict | None:
    """Voce del wiki con i soli campi attesi e chunk esistenti; None se inutilizzabile"""
    if not isinstance(topic, dict) or not str(topic.get("titolo", "")).strip():
        return None
    chunks = []
    for value in topic.get("chunk") or []:
        try:
            index = int(value)
        except (TypeError, ValueError):
            continue
        if index in valid_chunks and index not in chunks:
            chunks.append(index)
    if not chunks:
        return None

    def strings(key: str) -> list[str]:
        values = topic.get(key) or []
        return [str(v).strip() for v in values if str(v).strip()] if isinstance(values, list) else []

    return {
        "titolo": str(topic["titolo"]).strip(),
        "riassunto": str(topic.get("riassunto", "")).strip(),
        "parole_chiave": strings("parole_chiave"),
        "domande": strings("domande"),
        "chunk": sorted(chunks),
    }


async def build_wiki(filename: str, chunks: list[dict], llm: LLMProvider | None = None) -> dict:
    """chunks: [{"index", "page_number", "text"}] nell'ordine del documento.

    1. Panoramica: dall'inizio di ogni pagina il modello scrive il riassunto e sceglie
       le pagine da indicizzare (in un manuale tradotto, una sola lingua).
    2. Argomenti: il testo di quelle pagine, in parti lette in parallelo."""
    llm = llm or get_llm()
    options = {"model": settings.WIKI_MODEL, "effort": settings.WIKI_EFFORT}
    readable = [{**c, "text": searchable_text(c["text"])} for c in chunks]

    page_starts: dict[int, str] = {}
    for chunk in readable:
        page_starts.setdefault(chunk["page_number"], " ".join(chunk["text"].split())[:PAGE_START_CHARS])
    outline = parse_json_object(await complete(
        llm,
        WIKI_OUTLINE_PROMPT,
        [{"role": "user", "content": build_outline_prompt(filename, sorted(page_starts.items()))}],
        **options,
    ))
    pages = _pages_to_index(outline, set(page_starts))
    selected = [c for c in readable if c["page_number"] in pages]

    semaphore = asyncio.Semaphore(max(1, settings.WIKI_CONCURRENCY))

    async def topics_of(part: list[dict]) -> list:
        async with semaphore:
            text = await complete(
                llm,
                WIKI_TOPICS_PROMPT,
                [{"role": "user", "content": build_topics_prompt(filename, part)}],
                **options,
            )
        return parse_json_object(text).get("argomenti") or []

    parts = _split(selected, settings.WIKI_PART_CHARS)
    results = await asyncio.gather(*(topics_of(part) for part in parts))

    valid = {c["index"] for c in selected}
    topics = [t for raw in results for t in (_clean_topic(r, valid) for r in raw) if t]
    if not topics:
        raise ValueError("il modello non ha prodotto argomenti utilizzabili")
    languages = outline.get("lingue")
    return {
        "riassunto": str(outline.get("riassunto", "")).strip(),
        "lingue": [str(code) for code in languages] if isinstance(languages, list) else [],
        "argomenti": topics,
    }


async def build_document(session_factory, document_id: str, llm: LLMProvider | None = None) -> bool:
    """Costruisce e salva il wiki di un documento. False se non è riuscito."""
    async with session_factory() as db:
        document = await db.get(Document, document_id)
        if document is None:  # eliminato nel frattempo
            return False
        filename = document.filename
        result = await db.execute(
            select(DocumentChunk.chunk_index, DocumentChunk.page_number, DocumentChunk.text)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
        )
        chunks = [{"index": i, "page_number": p, "text": t} for i, p, t in result.all()]

    wiki, status = None, "failed"
    if chunks:
        try:
            wiki = await build_wiki(filename, chunks, llm)
            status = "ready"
            logger.info("Wiki di %s: %d argomenti", filename, len(wiki["argomenti"]))
        except Exception:
            logger.exception("Wiki di %s non costruito", filename)

    async with session_factory() as db:
        document = await db.get(Document, document_id)
        if document is None:
            return False
        document.wiki = wiki
        document.wiki_status = status
        await db.commit()
    return status == "ready"


async def build_pending(session_factory, llm: LLMProvider | None = None) -> int:
    """Costruisce, uno alla volta, i wiki dei documenti che non ce l'hanno ancora
    (appena caricati o caricati quando non c'era un modello). Restituisce quanti."""
    llm = llm or get_llm()
    if llm.offline:
        return 0
    attempted: set[str] = set()
    built = 0
    while True:
        async with session_factory() as db:
            query = (
                select(Document.id)
                .where(or_(Document.wiki_status.is_(None), Document.wiki_status == "pending"))
                .order_by(Document.created_at)
            )
            if attempted:
                query = query.where(Document.id.not_in(attempted))
            document_id = await db.scalar(query.limit(1))
        if document_id is None:
            return built
        attempted.add(document_id)
        if await build_document(session_factory, document_id, llm):
            built += 1


def schedule(session_factory) -> None:
    """Avvia in background la costruzione dei wiki mancanti, se non è già in corso;
    se lo è, il ciclo fa un altro giro per i documenti appena caricati."""
    global _task, _rerun
    if not settings.WIKI_AUTO_BUILD or get_llm().offline:
        return
    if _task is None or _task.done():
        _task = asyncio.create_task(_run(session_factory))
    else:
        _rerun = True


async def _run(session_factory) -> None:
    global _rerun
    while True:
        _rerun = False
        try:
            built = await build_pending(session_factory)
            if built:
                logger.info("Costruiti %d wiki", built)
        except Exception:
            logger.exception("Costruzione dei wiki interrotta")
        if not _rerun:
            return


def stop() -> None:
    """Interrompe la costruzione in corso (allo spegnimento dell'app)"""
    if _task is not None and not _task.done():
        _task.cancel()
