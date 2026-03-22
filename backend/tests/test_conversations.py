def test_create_and_list_conversations(client):
    created = client.post("/api/conversations", json={"title": "Ricerca"})
    assert created.status_code == 201
    conversation = created.json()
    assert conversation["title"] == "Ricerca"
    assert conversation["messages"] == []

    listed = client.get("/api/conversations").json()
    assert [c["id"] for c in listed] == [conversation["id"]]


def test_query_creates_conversation_with_messages(client):
    answer = client.post("/api/query", json={"query": "Ciao"}).json()
    conversation_id = answer["conversation_id"]

    detail = client.get(f"/api/conversations/{conversation_id}").json()
    assert [m["role"] for m in detail["messages"]] == ["user", "assistant"]
    assert detail["messages"][0]["content"] == "Ciao"
    assert detail["messages"][1]["id"] == answer["message_id"]
    assert detail["message_count"] == 2


def test_conversations_are_ordered_by_last_activity(client):
    first = client.post("/api/conversations", json={}).json()
    second = client.post("/api/conversations", json={}).json()
    client.post("/api/query", json={"query": "Ciao", "conversation_id": first["id"]})

    listed = [c["id"] for c in client.get("/api/conversations").json()]
    assert listed == [first["id"], second["id"]]


def test_rename_conversation(client):
    conversation = client.post("/api/conversations", json={}).json()
    response = client.patch(f"/api/conversations/{conversation['id']}", json={"title": "  Nuovo titolo "})
    assert response.status_code == 200
    assert response.json()["title"] == "Nuovo titolo"


def test_update_document_selection_ignores_unknown_ids(client):
    from tests.utils import make_pdf

    pdf = make_pdf(["Testo"])
    doc = client.post("/api/documents", files=[("files", ("a.pdf", pdf, "application/pdf"))]).json()[0]
    conversation = client.post("/api/conversations", json={}).json()

    response = client.patch(
        f"/api/conversations/{conversation['id']}",
        json={"document_ids": [doc["id"], "inesistente"]},
    )
    assert response.json()["document_ids"] == [doc["id"]]

    # eliminando il documento sparisce anche dalla selezione
    client.delete(f"/api/documents/{doc['id']}")
    assert client.get(f"/api/conversations/{conversation['id']}").json()["document_ids"] == []


def test_delete_conversation(client):
    conversation_id = client.post("/api/query", json={"query": "Ciao"}).json()["conversation_id"]
    assert client.delete(f"/api/conversations/{conversation_id}").status_code == 204
    assert client.get(f"/api/conversations/{conversation_id}").status_code == 404
    assert client.get("/api/conversations").json() == []


def test_unknown_conversation_returns_404(client):
    assert client.get("/api/conversations/nope").status_code == 404
    assert client.patch("/api/conversations/nope", json={"title": "x"}).status_code == 404
    assert client.delete("/api/conversations/nope").status_code == 404


def test_first_question_becomes_title(client):
    conversation_id = client.post(
        "/api/query", json={"query": "Quali sono le   scadenze\ndel contratto?"}
    ).json()["conversation_id"]
    client.post("/api/query", json={"query": "Altra domanda", "conversation_id": conversation_id})

    detail = client.get(f"/api/conversations/{conversation_id}").json()
    assert detail["title"] == "Quali sono le scadenze del contratto?"


def test_existing_title_is_kept(client):
    conversation = client.post("/api/conversations", json={"title": "Mio titolo"}).json()
    client.post("/api/query", json={"query": "Ciao", "conversation_id": conversation["id"]})
    assert client.get(f"/api/conversations/{conversation['id']}").json()["title"] == "Mio titolo"


def test_make_title_truncates_on_word_boundary():
    from src.services.conversation_service import make_title

    title = make_title("parola " * 20, max_length=30)
    assert title.endswith("…")
    assert len(title) <= 31
    assert "parol…" not in title
