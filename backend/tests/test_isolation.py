"""Ogni utente vede e usa solo i propri documenti e conversazioni"""
import pytest

from tests.conftest import auth_headers
from tests.utils import make_pdf


@pytest.fixture
def users(anon_client):
    return (
        auth_headers(anon_client, "alice@example.com"),
        auth_headers(anon_client, "bob@example.com"),
    )


def upload(client, headers, name, text):
    pdf = make_pdf([text])
    return client.post(
        "/api/documents", headers=headers, files=[("files", (name, pdf, "application/pdf"))]
    ).json()[0]


def test_documents_are_private(anon_client, users):
    alice, bob = users
    doc = upload(anon_client, alice, "segreto.pdf", "Il codice segreto è 1234.")

    assert anon_client.get("/api/documents", headers=bob).json() == []
    assert anon_client.get(f"/api/documents/{doc['id']}", headers=bob).status_code == 404
    assert anon_client.get(f"/api/documents/{doc['id']}/file", headers=bob).status_code == 404
    assert anon_client.delete(f"/api/documents/{doc['id']}", headers=bob).status_code == 404
    assert len(anon_client.get("/api/documents", headers=alice).json()) == 1


def test_conversations_are_private(anon_client, users):
    alice, bob = users
    conversation_id = anon_client.post(
        "/api/query", headers=alice, json={"query": "Ciao"}
    ).json()["conversation_id"]

    assert anon_client.get("/api/conversations", headers=bob).json() == []
    assert anon_client.get(f"/api/conversations/{conversation_id}", headers=bob).status_code == 404
    assert anon_client.patch(
        f"/api/conversations/{conversation_id}", headers=bob, json={"title": "x"}
    ).status_code == 404
    assert anon_client.delete(f"/api/conversations/{conversation_id}", headers=bob).status_code == 404
    # non si può scrivere in una conversazione altrui
    assert anon_client.post(
        "/api/query", headers=bob, json={"query": "Ciao", "conversation_id": conversation_id}
    ).status_code == 404


def test_query_ignores_documents_of_other_users(anon_client, users):
    alice, bob = users
    doc = upload(anon_client, alice, "segreto.pdf", "Il codice segreto è 1234.")

    response = anon_client.post(
        "/api/query", headers=bob, json={"query": "Qual è il codice segreto?", "document_ids": [doc["id"]]}
    ).json()
    assert response["sources"] == []

    # e la libreria "intera" di Bob non include i documenti di Alice
    response = anon_client.post(
        "/api/query", headers=bob, json={"query": "Qual è il codice segreto?"}
    ).json()
    assert response["sources"] == []
