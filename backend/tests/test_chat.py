import json

from tests.utils import make_pdf


def upload(client, name, pages):
    pdf = make_pdf(pages)
    return client.post("/api/documents", files=[("files", (name, pdf, "application/pdf"))]).json()[0]


def test_query_without_documents(client):
    response = client.post("/api/query", json={"query": "Ciao"})
    assert response.status_code == 200
    body = response.json()
    assert body["sources"] == []
    assert body["conversation_id"]
    assert body["cached"] is False


def test_query_rejects_empty_text(client):
    assert client.post("/api/query", json={"query": ""}).status_code == 422


def test_query_uses_selected_documents(client):
    monumenti = upload(client, "monumenti.pdf", [
        "Il Colosseo fu inaugurato nell'anno 80.",
        "La Torre Eiffel misura 330 metri di altezza.",
    ])
    upload(client, "altro.pdf", ["La Torre Eiffel è dipinta di marrone."])

    response = client.post("/api/query", json={
        "query": "Quanti metri misura la Torre Eiffel?",
        "document_ids": [monumenti["id"]],
    })
    assert response.status_code == 200
    sources = response.json()["sources"]
    assert {s["name"] for s in sources} == {"monumenti.pdf"}
    eiffel = next(s for s in sources if "330" in s["content"])
    assert eiffel["page"] == 2
    assert eiffel["document_id"] == monumenti["id"]


def test_query_without_selection_searches_whole_library(client):
    upload(client, "a.pdf", ["Il Colosseo fu inaugurato nell'anno 80."])
    upload(client, "b.pdf", ["La Torre Eiffel misura 330 metri."])

    sources = client.post("/api/query", json={"query": "Torre Eiffel metri"}).json()["sources"]
    assert sources[0]["name"] == "b.pdf"


def test_query_is_cached_on_repeat(client):
    first = client.post("/api/query", json={"query": "Domanda ripetuta"}).json()
    data = {"query": "Domanda ripetuta", "conversation_id": first["conversation_id"]}
    second = client.post("/api/query", json=data).json()
    assert first["cached"] is False
    assert second["cached"] is True


def test_selection_is_saved_on_the_conversation(client):
    a = upload(client, "a.pdf", ["Il Colosseo fu inaugurato nell'anno 80."])
    upload(client, "b.pdf", ["Il Colosseo è a Roma."])

    first = client.post("/api/query", json={"query": "Colosseo", "document_ids": [a["id"]]}).json()
    conversation_id = first["conversation_id"]

    # senza document_ids viene riusata la selezione salvata
    second = client.post(
        "/api/query", json={"query": "Quando fu inaugurato il Colosseo?", "conversation_id": conversation_id}
    ).json()
    assert {s["name"] for s in second["sources"]} == {"a.pdf"}
    detail = client.get(f"/api/conversations/{conversation_id}").json()
    assert detail["document_ids"] == [a["id"]]


def test_llm_errors_are_returned_with_status(client, monkeypatch):
    from src.api import chat
    from src.services.llm import LLMError

    async def boom(*args, **kwargs):
        raise LLMError("Troppe richieste", 429)

    monkeypatch.setattr(chat.ai_service, "generate_response", boom)
    response = client.post("/api/query", json={"query": "x"})
    assert response.status_code == 429
    assert response.json()["detail"] == "Troppe richieste"


def test_messages_are_persisted(client):
    import asyncio
    from sqlalchemy import select
    from src import database
    from src.models.db_models import Message

    conversation_id = client.post("/api/query", json={"query": "Domanda salvata"}).json()["conversation_id"]

    async def load():
        async with database.SessionLocal() as db:
            rows = await db.execute(select(Message).where(Message.conversation_id == conversation_id))
            return rows.scalars().all()

    messages = asyncio.run(load())
    assert [m.role for m in messages] == ["user", "assistant"]
    assert messages[0].content == "Domanda salvata"


def test_query_requires_authentication(anon_client):
    assert anon_client.post("/api/query", json={"query": "Ciao"}).status_code == 401


def test_unknown_conversation_id_is_rejected(client):
    response = client.post("/api/query", json={"query": "Ciao", "conversation_id": "inesistente"})
    assert response.status_code == 404


def test_failed_answer_leaves_no_empty_conversation(client, monkeypatch):
    from src.api import chat
    from src.services.llm import LLMError

    async def boom(*args, **kwargs):
        raise LLMError("Servizio non disponibile", 503)

    monkeypatch.setattr(chat.ai_service, "generate_response", boom)
    assert client.post("/api/query", json={"query": "x", "document_ids": []}).status_code == 503
    assert client.get("/api/conversations").json() == []


def test_database_is_not_locked_while_the_answer_is_generated(client, monkeypatch):
    """Con un modello reale la generazione dura decine di secondi: nel frattempo
    gli altri utenti devono poter scrivere nel database"""
    from src import database
    from src.api import chat
    from src.models.db_models import User

    async def answer_while_someone_writes(query, chunks, history=None, wikis=None):
        async with database.SessionLocal() as other:
            other.add(User(email="altro@example.com", password_hash="x"))
            await other.commit()
        return "Risposta", [], []

    monkeypatch.setattr(chat.ai_service, "generate_response", answer_while_someone_writes)
    response = client.post("/api/query", json={"query": "Domanda", "document_ids": []})
    assert response.status_code == 200
    detail = client.get(f"/api/conversations/{response.json()['conversation_id']}").json()
    assert [m["content"] for m in detail["messages"]] == ["Domanda", "Risposta"]


def read_events(response) -> list[tuple[str, dict]]:
    """Eventi Server-Sent Events della risposta come (nome, dati)"""
    events = []
    for block in response.text.strip().split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines())
        events.append((fields["event"], json.loads(fields["data"])))
    return events


def test_stream_sends_text_then_the_complete_answer(client):
    monumenti = upload(client, "monumenti.pdf", ["La Torre Eiffel misura 330 metri di altezza."])

    response = client.post("/api/query/stream", json={"query": "Quanti metri misura la Torre Eiffel?"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")

    events = read_events(response)
    *deltas, (last, done) = events
    assert last == "done"
    assert len(deltas) > 1 and all(name == "delta" for name, _ in deltas)
    assert "".join(data["text"] for _, data in deltas).strip() == done["answer"]
    assert done["sources"][0]["document_id"] == monumenti["id"]
    assert done["cached"] is False

    detail = client.get(f"/api/conversations/{done['conversation_id']}").json()
    assert detail["title"] == "Quanti metri misura la Torre Eiffel?"
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]
    assert detail["messages"][1]["id"] == done["message_id"]
    assert detail["messages"][1]["content"] == done["answer"]


def test_stream_repeated_question_comes_from_cache(client):
    first = read_events(client.post("/api/query/stream", json={"query": "Domanda ripetuta"}))[-1][1]

    data = {"query": "Domanda ripetuta", "conversation_id": first["conversation_id"]}
    events = read_events(client.post("/api/query/stream", json=data))
    assert [name for name, _ in events] == ["done"]
    assert events[0][1]["cached"] is True
    assert events[0][1]["answer"] == first["answer"]


def test_stream_reports_llm_errors_as_events(client, monkeypatch):
    from src.api import chat
    from src.services.llm import LLMError

    class FailingLLM:
        name = "failing"

        async def stream(self, system, messages):
            yield "Inizio "
            raise LLMError("Il servizio AI non è al momento disponibile.", 503)

    monkeypatch.setattr(chat.ai_service, "_llm", FailingLLM())
    events = read_events(client.post("/api/query/stream", json={"query": "x"}))
    assert events[0] == ("delta", {"text": "Inizio "})
    assert events[-1] == (
        "error",
        {"detail": "Il servizio AI non è al momento disponibile.", "status_code": 503},
    )
    # una risposta incompleta non viene salvata
    assert client.get("/api/conversations").json() == []


def test_stream_rejects_unknown_conversation_before_streaming(client):
    response = client.post("/api/query/stream", json={"query": "Ciao", "conversation_id": "inesistente"})
    assert response.status_code == 404
    assert response.json()["detail"] == "Conversazione non trovata"


def upload_guide(client):
    from tests.utils import make_pdf_with_images, make_png

    pdf = make_pdf_with_images([["Per esportare il report apri il menu File", make_png(), "Poi scegli Esporta"]])
    return client.post("/api/documents", files=[("files", ("guida.pdf", pdf, "application/pdf"))]).json()[0]


def test_answer_includes_the_images_it_shows(client):
    doc = upload_guide(client)
    body = client.post("/api/query", json={"query": "Come esporto il report?"}).json()

    [image] = body["images"]
    assert f"[img:{image['id']}]" in body["answer"]
    assert image["document_id"] == doc["id"]
    assert image["page"] == 1
    assert image["description"] == "Immagine a pagina 1"  # modalità demo
    image_file = client.get(f"/api/documents/{doc['id']}/images/{image['image_id']}")
    assert image_file.status_code == 200

    # le immagini restano sul messaggio salvato
    detail = client.get(f"/api/conversations/{body['conversation_id']}").json()
    assert detail["messages"][1]["images"] == body["images"]
    assert detail["messages"][0]["images"] == []


def test_stream_sends_available_images_before_the_text(client):
    upload_guide(client)
    events = read_events(client.post("/api/query/stream", json={"query": "Come esporto il report?"}))

    assert events[0][0] == "images"
    available = events[0][1]["images"]
    assert events[1][0] == "delta"
    done = events[-1][1]
    assert done["images"] == available
    assert f"[img:{available[0]['id']}]" in done["answer"]

    # anche dalla cache
    data = {"query": "Come esporto il report?", "conversation_id": done["conversation_id"]}
    cached = read_events(client.post("/api/query/stream", json=data))[-1][1]
    assert cached["cached"] is True and cached["images"] == done["images"]
