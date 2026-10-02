import asyncio
import json
import re

import pytest
from sqlalchemy import select

from src import database
from src.config import settings
from src.models.db_models import Document
from src.services import wiki_service
from src.services.ai_service import AIService
from src.services.image_markers import make_marker
from src.services.prompts import ROUTING_PROMPT, WIKI_OUTLINE_PROMPT, WIKI_TOPICS_PROMPT
from tests.utils import make_pdf

ROUTING_START = ROUTING_PROMPT.split("{", 1)[0]


class WikiLLM:
    """Finto modello per il wiki: risponde ai prompt di panoramica, voci e scelta
    degli argomenti e registra ogni chiamata"""

    name = "fake"
    offline = False

    def __init__(self, routing=None, outline=None, answer="Ecco la risposta [1]."):
        self.routing = routing  # id scelti, oppure funzione(richiesta) -> id, oppure eccezione
        self.outline = outline or {"riassunto": "Un manuale.", "lingue": ["it"], "pagine": [[1, 999]]}
        self.answer = answer
        self.calls = []

    async def stream(self, system, messages, model=None, effort=None):
        content = messages[-1]["content"]
        self.calls.append({"system": system, "content": content, "model": model, "effort": effort})
        yield self._respond(system, content)

    async def describe_image(self, image, media_type, prompt):
        return ""

    def _respond(self, system, content):
        if system == WIKI_OUTLINE_PROMPT:
            return "Ecco la panoramica:\n```json\n" + json.dumps(self.outline) + "\n```"
        if system == WIKI_TOPICS_PROMPT:
            # una voce per chunk, intitolata con la sua prima riga, più una voce non valida
            chunks = re.findall(r"\[c(\d+)\] \(pagina \d+\)\n([^\n]*)", content)
            topics = [{"titolo": first[:40], "riassunto": first, "parole_chiave": ["x"],
                       "domande": ["?"], "chunk": [int(n)]} for n, first in chunks]
            topics.append({"titolo": "Inventata", "chunk": [999]})
            return json.dumps({"argomenti": topics})
        if system.startswith(ROUTING_START):
            if isinstance(self.routing, Exception):
                raise self.routing
            chosen = self.routing(content) if callable(self.routing) else self.routing or []
            return json.dumps({"argomenti": chosen})
        return self.answer

    def calls_with(self, system_start):
        return [c for c in self.calls if c["system"].startswith(system_start)]


@pytest.fixture
def use_llm(monkeypatch):
    """Usa il finto modello al posto di get_llm in tutta l'app"""
    from src.api import chat, documents
    from src.services import ai_service, document_service, image_service

    def install(llm):
        for module in (wiki_service, document_service, image_service, ai_service, documents):
            monkeypatch.setattr(module, "get_llm", lambda: llm)
        monkeypatch.setattr(chat.ai_service, "_llm", llm)
        return llm

    return install


def chunk(index, page, text, document_id="doc-1", filename="manuale.pdf"):
    return {"document_id": document_id, "chunk_index": index, "filename": filename,
            "page_number": page, "text": text}


MANUAL = [
    chunk(0, 1, "Manuale del frigorifero. Indice."),
    chunk(1, 2, "Pulizia: usare acqua tiepida e un panno morbido."),
    chunk(2, 3, "Sbrinamento: lo scomparto frigo si sbrina automaticamente."),
    chunk(3, 4, "Arresto: portare il termostato in posizione 0."),
]


def wiki_of(topics, document_id="doc-1", filename="manuale.pdf"):
    return {"document_id": document_id, "filename": filename, "wiki": {
        "riassunto": "Manuale del frigorifero.",
        "argomenti": [{"titolo": t, "riassunto": t, "parole_chiave": [], "domande": [], "chunk": c}
                      for t, c in topics],
    }}


WIKI = wiki_of([("Pulizia dell'interno", [1]), ("Sbrinamento automatico", [2]), ("Spegnere il frigo", [3])])


# ============= Costruzione =============

async def test_wiki_indexes_only_the_chosen_pages_in_parallel_parts(monkeypatch):
    monkeypatch.setattr(settings, "WIKI_PART_CHARS", 60)
    monkeypatch.setattr(settings, "WIKI_MODEL", "claude-haiku-5-5")
    chunks = [{"index": i, "page_number": p, "text": t} for i, p, t in [
        (0, 1, "Pulizia del frigorifero con acqua tiepida."),
        (1, 2, "Sbrinamento automatico dello scomparto frigo."),
        (2, 3, "Limpieza del frigorífico con agua tibia."),  # traduzione da non indicizzare
        (3, 2, make_marker("6f1c2b0e-3d4a-4f5b-8c9d-0e1f2a3b4c5d", "Schema del termostato")),
    ]]
    llm = WikiLLM(outline={"riassunto": "Manuale del frigorifero.", "lingue": ["it", "es"], "pagine": [[1, 2]]})
    wiki = await wiki_service.build_wiki("frigo.pdf", chunks, llm)

    assert wiki["riassunto"] == "Manuale del frigorifero."
    assert wiki["lingue"] == ["it", "es"]
    # una voce per chunk delle pagine scelte; la voce con chunk inesistenti è scartata
    assert sorted(t["chunk"][0] for t in wiki["argomenti"]) == [0, 1, 3]
    assert "Inventata" not in [t["titolo"] for t in wiki["argomenti"]]

    outline_call = llm.calls_with(WIKI_OUTLINE_PROMPT)[0]
    assert "[pagina 3] Limpieza" in outline_call["content"]
    assert outline_call["model"] == "claude-haiku-5-5"
    parts = llm.calls_with(WIKI_TOPICS_PROMPT)
    assert len(parts) > 1  # testo diviso in più parti
    texts = "".join(p["content"] for p in parts)
    assert "Limpieza" not in texts
    assert "Immagine: Schema del termostato" in texts and "[[img:" not in texts


async def test_wiki_without_usable_topics_fails():
    class Empty(WikiLLM):
        def _respond(self, system, content):
            return json.dumps({"riassunto": "x", "pagine": [[1, 1]]}) if system == WIKI_OUTLINE_PROMPT \
                else "nessun JSON qui"

    with pytest.raises(ValueError):
        await wiki_service.build_wiki("a.pdf", [{"index": 0, "page_number": 1, "text": "Testo"}], Empty())


def upload(client, name, pages):
    pdf = make_pdf(pages)
    return client.post("/api/documents", files=[("files", (name, pdf, "application/pdf"))]).json()[0]


def test_uploaded_documents_get_their_wiki_in_the_background(client, use_llm):
    llm = use_llm(WikiLLM())
    doc = upload(client, "manuale.pdf", ["Pulizia con acqua tiepida.", "Sbrinamento automatico."])
    assert doc["index_status"] == "pending"

    assert asyncio.run(wiki_service.build_pending(database.SessionLocal, llm)) == 1
    assert client.get(f"/api/documents/{doc['id']}").json()["index_status"] == "ready"
    # niente da fare la seconda volta
    assert asyncio.run(wiki_service.build_pending(database.SessionLocal, llm)) == 0

    async def load():
        async with database.SessionLocal() as db:
            return (await db.execute(select(Document.wiki).where(Document.id == doc["id"]))).scalar_one()

    titles = [t["titolo"] for t in asyncio.run(load())["argomenti"]]
    assert titles == ["Pulizia con acqua tiepida.", "Sbrinamento automatico."]


def test_failed_wiki_is_reported_and_not_retried(client, use_llm):
    llm = use_llm(WikiLLM(outline={"pagine": "non valido"}))
    llm._respond = lambda system, content: "errore"
    doc = upload(client, "manuale.pdf", ["Testo"])

    assert asyncio.run(wiki_service.build_pending(database.SessionLocal, llm)) == 0
    assert client.get(f"/api/documents/{doc['id']}").json()["index_status"] == "failed"
    assert asyncio.run(wiki_service.build_pending(database.SessionLocal, llm)) == 0


def test_documents_uploaded_without_a_model_get_a_wiki_later(client, use_llm):
    doc = upload(client, "manuale.pdf", ["Testo da indicizzare"])  # modalità demo
    assert doc["index_status"] == "keywords"

    llm = use_llm(WikiLLM())  # poi l'app riparte con un modello
    assert client.get(f"/api/documents/{doc['id']}").json()["index_status"] == "pending"
    assert asyncio.run(wiki_service.build_pending(database.SessionLocal, llm)) == 1


# ============= Scelta degli argomenti =============

async def test_chosen_topics_bring_their_original_chunks():
    llm = WikiLLM(routing=["A3", "A1"])
    excerpts = await AIService(llm=llm).retrieve("Come si spegne?", MANUAL, [], [WIKI])

    assert [e["page_number"] for e in excerpts] == [2, 4]  # nell'ordine del documento
    assert [e["topic"] for e in excerpts] == ["Pulizia dell'interno", "Spegnere il frigo"]
    assert excerpts[1]["text"] == "Arresto: portare il termostato in posizione 0."

    [call] = llm.calls_with(ROUTING_START)
    assert "A3. Spegnere il frigo" in call["system"]  # l'indice sta nel system prompt (cache)
    assert call["content"].endswith("Domanda: Come si spegne?")
    assert call["effort"] == "low"


async def test_routing_sees_the_conversation():
    llm = WikiLLM(routing=["A2"])
    history = [
        {"role": "user", "content": "Devo sbrinarlo io?"},
        {"role": "assistant", "content": "No, si sbrina da solo [1] [img:2]."},
    ]
    excerpts = await AIService(llm=llm).retrieve("non ho capito", MANUAL, history, [WIKI])
    assert [e["page_number"] for e in excerpts] == [3]

    request = llm.calls_with(ROUTING_START)[0]["content"]
    assert "Utente: Devo sbrinarlo io?" in request
    assert "Assistente: No, si sbrina da solo [1]." in request  # senza numeri di immagini


async def test_no_topic_means_no_excerpts():
    llm = WikiLLM(routing=[])
    assert await AIService(llm=llm).retrieve("Ciao!", MANUAL, [], [WIKI]) == []


async def test_topics_beyond_the_text_budget_are_left_out(monkeypatch):
    monkeypatch.setattr(settings, "WIKI_MAX_CONTEXT_CHARS", 60)
    llm = WikiLLM(routing=["A1", "A2", "A3"])
    excerpts = await AIService(llm=llm).retrieve("Manutenzione?", MANUAL, [], [WIKI])
    assert [e["topic"] for e in excerpts] == ["Pulizia dell'interno"]


async def test_routing_failure_falls_back_to_keyword_search():
    llm = WikiLLM(routing=RuntimeError("servizio non disponibile"))
    excerpts = await AIService(llm=llm).retrieve("termostato posizione arresto", MANUAL, [], [WIKI])
    assert 4 in [e["page_number"] for e in excerpts]
    assert all(e["topic"] is None for e in excerpts)


async def test_documents_without_wiki_use_keyword_search():
    other = [chunk(0, 1, "Garanzia: due anni dalla data di acquisto.", "doc-2", "garanzia.pdf")]
    llm = WikiLLM(routing=["A3"])
    excerpts = await AIService(llm=llm).retrieve("Quanto dura la garanzia?", MANUAL + other, [], [WIKI])
    assert {(e["filename"], e["page_number"]) for e in excerpts} == {("manuale.pdf", 4), ("garanzia.pdf", 1)}


async def test_offline_model_never_routes():
    from src.services.llm.mock import MockProvider

    excerpts = await AIService(llm=MockProvider()).retrieve("termostato arresto", MANUAL, [], [WIKI])
    assert all(e["topic"] is None for e in excerpts)


async def test_sources_found_with_the_wiki_show_their_topic():
    llm = WikiLLM(routing=["A3"], answer="Porta il termostato su 0 [1].")
    answer, sources, _ = await AIService(llm=llm).generate_response("Come si spegne?", MANUAL, [], [WIKI])
    [source] = sources
    assert source.topic == "Spegnere il frigo"
    assert source.confidence is None


# ============= Dall'API =============

def test_chat_uses_the_wiki_end_to_end(client, use_llm):
    routing_requests = []

    def route(request):
        routing_requests.append(request)
        return ["A2"]

    llm = use_llm(WikiLLM(routing=route, answer="Si sbrina da solo [1]."))
    upload(client, "manuale.pdf", ["Pulizia con acqua tiepida.", "Sbrinamento automatico dello scomparto."])
    asyncio.run(wiki_service.build_pending(database.SessionLocal, llm))

    first = client.post("/api/query", json={"query": "Devo sbrinarlo io?"}).json()
    assert first["sources"][0]["topic"] == "Sbrinamento automatico dello scomparto."
    assert first["sources"][0]["page"] == 2

    client.post("/api/query", json={"query": "non ho capito", "conversation_id": first["conversation_id"]})
    assert "Utente: Devo sbrinarlo io?" in routing_requests[-1]


def test_answers_given_before_the_wiki_was_ready_are_not_reused(client, use_llm):
    llm = use_llm(WikiLLM(routing=["A1"], answer="Risposta [1]."))
    upload(client, "manuale.pdf", ["Pulizia con acqua tiepida.", "Sbrinamento automatico."])
    ask = {"query": "Come pulisco il frigo?"}

    first = client.post("/api/query", json=ask).json()  # wiki in preparazione
    ask["conversation_id"] = first["conversation_id"]
    assert client.post("/api/query", json=ask).json()["cached"] is True

    asyncio.run(wiki_service.build_pending(database.SessionLocal, llm))
    after = client.post("/api/query", json=ask).json()
    assert after["cached"] is False  # rigenerata con il wiki
    assert after["sources"][0]["topic"] == "Pulizia con acqua tiepida."
    assert client.post("/api/query", json=ask).json()["cached"] is True


def test_wiki_endpoint_shows_topics_with_their_pages(anon_client, use_llm):
    from tests.conftest import auth_headers

    alice = auth_headers(anon_client, "alice@example.com")
    bob = auth_headers(anon_client, "bob@example.com")
    llm = use_llm(WikiLLM(outline={"riassunto": "Manuale del frigo.", "lingue": ["it"], "pagine": [[1, 9]]}))
    pdf = make_pdf(["Pulizia con acqua tiepida.", "Sbrinamento automatico."])
    doc = anon_client.post("/api/documents", files=[("files", ("m.pdf", pdf, "application/pdf"))],
                           headers=alice).json()[0]
    url = f"/api/documents/{doc['id']}/wiki"

    pending = anon_client.get(url, headers=alice).json()
    assert pending == {"status": "pending", "summary": None, "languages": [], "topics": []}

    asyncio.run(wiki_service.build_pending(database.SessionLocal, llm))
    wiki = anon_client.get(url, headers=alice).json()
    assert wiki["status"] == "ready"
    assert wiki["summary"] == "Manuale del frigo."
    assert wiki["languages"] == ["it"]
    assert [(t["title"], t["pages"]) for t in wiki["topics"]] == [
        ("Pulizia con acqua tiepida.", [1]),
        ("Sbrinamento automatico.", [2]),
    ]
    assert wiki["topics"][0]["keywords"] == ["x"] and wiki["topics"][0]["questions"] == ["?"]

    assert anon_client.get(url, headers=bob).status_code == 404
