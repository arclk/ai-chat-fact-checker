from tests.utils import make_pdf


def upload(client, name, pages):
    pdf = make_pdf(pages)
    return client.post("/api/documents", files=[("files", (name, pdf, "application/pdf"))]).json()[0]


def test_query_without_documents(client):
    response = client.post("/api/query", json={"query": "Ciao"})
    assert response.status_code == 200
    body = response.json()
    assert body["sources"] == []
    assert body["session_id"]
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
        "session_id": "s1",
        "document_ids": [monumenti["id"]],
    })
    assert response.status_code == 200
    sources = response.json()["sources"]
    assert {s["name"] for s in sources} == {"monumenti.pdf"}
    assert sources[0]["page"] == 2
    assert sources[0]["document_id"] == monumenti["id"]
    assert "330" in sources[0]["content"]


def test_query_without_selection_searches_whole_library(client):
    upload(client, "a.pdf", ["Il Colosseo fu inaugurato nell'anno 80."])
    upload(client, "b.pdf", ["La Torre Eiffel misura 330 metri."])

    sources = client.post("/api/query", json={"query": "Torre Eiffel metri"}).json()["sources"]
    assert sources[0]["name"] == "b.pdf"


def test_query_is_cached_on_repeat(client):
    data = {"query": "Domanda ripetuta", "session_id": "s-cache"}
    first = client.post("/api/query", json=data).json()
    second = client.post("/api/query", json=data).json()
    assert first["cached"] is False
    assert second["cached"] is True


def test_session_counts_messages(client):
    client.post("/api/query", json={"query": "Prima domanda", "session_id": "s-hist"})
    client.post("/api/query", json={"query": "Seconda domanda", "session_id": "s-hist"})
    assert client.get("/api/session/s-hist").json()["message_count"] == 4

    client.post("/api/session/s-hist/clear")
    assert client.get("/api/session/s-hist").json()["message_count"] == 0


def test_llm_errors_are_returned_with_status(client, monkeypatch):
    from src.api import chat
    from src.services.llm import LLMError

    async def boom(*args, **kwargs):
        raise LLMError("Troppe richieste", 429)

    monkeypatch.setattr(chat.ai_service, "generate_response", boom)
    response = client.post("/api/query", json={"query": "x", "session_id": "s-err"})
    assert response.status_code == 429
    assert response.json()["detail"] == "Troppe richieste"


def test_messages_are_persisted(client):
    import asyncio
    from sqlalchemy import select
    from src import database
    from src.models.db_models import Message

    client.post("/api/query", json={"query": "Domanda salvata", "session_id": "s-db"})

    async def load():
        async with database.SessionLocal() as db:
            rows = await db.execute(select(Message).where(Message.conversation_id == "s-db"))
            return rows.scalars().all()

    messages = asyncio.run(load())
    assert [m.role for m in messages] == ["user", "assistant"]
    assert messages[0].content == "Domanda salvata"
