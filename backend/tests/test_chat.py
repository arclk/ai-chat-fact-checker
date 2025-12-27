from tests.utils import make_pdf


def test_query_without_files(client):
    response = client.post("/api/query", data={"query": "Ciao"})
    assert response.status_code == 200
    body = response.json()
    assert body["sources"] == []
    assert body["session_id"]
    assert body["cached"] is False


def test_query_with_pdf_returns_relevant_source(client):
    pdf = make_pdf([
        "Il Colosseo fu inaugurato nell'anno 80.",
        "La Torre Eiffel misura 330 metri di altezza.",
    ])
    response = client.post(
        "/api/query",
        data={"query": "Quanti metri misura la Torre Eiffel?", "session_id": "s1"},
        files=[("files", ("monumenti.pdf", pdf, "application/pdf"))],
    )
    assert response.status_code == 200
    sources = response.json()["sources"]
    assert sources[0]["name"] == "monumenti.pdf"
    assert sources[0]["page"] == 2
    assert "330" in sources[0]["content"]


def test_query_is_cached_on_repeat(client):
    data = {"query": "Domanda ripetuta", "session_id": "s-cache"}
    first = client.post("/api/query", data=data).json()
    second = client.post("/api/query", data=data).json()
    assert first["cached"] is False
    assert second["cached"] is True


def test_session_counts_messages(client):
    client.post("/api/query", data={"query": "Prima domanda", "session_id": "s-hist"})
    client.post("/api/query", data={"query": "Seconda domanda", "session_id": "s-hist"})
    assert client.get("/api/session/s-hist").json()["message_count"] == 4

    client.post("/api/session/s-hist/clear")
    assert client.get("/api/session/s-hist").json()["message_count"] == 0


def test_llm_errors_are_returned_with_status(client, monkeypatch):
    from src.api import chat
    from src.services.llm import LLMError

    async def boom(*args, **kwargs):
        raise LLMError("Troppe richieste", 429)

    monkeypatch.setattr(chat.ai_service, "generate_response", boom)
    response = client.post("/api/query", data={"query": "x", "session_id": "s-err"})
    assert response.status_code == 429
    assert response.json()["detail"] == "Troppe richieste"


def test_messages_are_persisted(client):
    import asyncio
    from sqlalchemy import select
    from src import database
    from src.models.db_models import Message

    client.post("/api/query", data={"query": "Domanda salvata", "session_id": "s-db"})

    async def load():
        async with database.SessionLocal() as db:
            rows = await db.execute(select(Message).where(Message.conversation_id == "s-db"))
            return rows.scalars().all()

    messages = asyncio.run(load())
    assert [m.role for m in messages] == ["user", "assistant"]
    assert messages[0].content == "Domanda salvata"
