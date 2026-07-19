from tests.utils import make_pdf


def upload(client, name="doc.pdf", pages=("Testo di prova",)):
    pdf = make_pdf(list(pages))
    return client.post("/api/documents", files=[("files", (name, pdf, "application/pdf"))])


def test_upload_and_list_documents(client):
    response = upload(client, "manuale.pdf", ["Pagina uno", "Pagina due"])
    assert response.status_code == 201
    doc = response.json()[0]
    assert doc["filename"] == "manuale.pdf"
    assert doc["page_count"] == 2
    assert doc["chunk_count"] == 2

    listed = client.get("/api/documents").json()
    assert [d["id"] for d in listed] == [doc["id"]]


def test_upload_rejects_non_pdf(client):
    response = client.post(
        "/api/documents", files=[("files", ("note.txt", b"ciao", "text/plain"))]
    )
    assert response.status_code == 400


def test_upload_rejects_fake_pdf(client):
    response = client.post(
        "/api/documents", files=[("files", ("finto.pdf", b"non sono un pdf", "application/pdf"))]
    )
    assert response.status_code == 400


def test_get_and_download_document(client):
    doc = upload(client).json()[0]
    assert client.get(f"/api/documents/{doc['id']}").json()["filename"] == "doc.pdf"

    file = client.get(f"/api/documents/{doc['id']}/file")
    assert file.status_code == 200
    assert file.headers["content-type"] == "application/pdf"
    assert file.content.startswith(b"%PDF")


def test_delete_document(client, tmp_upload_dir):
    doc = upload(client).json()[0]
    assert len(list(tmp_upload_dir.iterdir())) == 1

    assert client.delete(f"/api/documents/{doc['id']}").status_code == 204
    assert list(tmp_upload_dir.iterdir()) == []
    assert client.get(f"/api/documents/{doc['id']}").status_code == 404
    assert client.get("/api/documents").json() == []


def test_uploaded_document_is_indexed(client):
    import asyncio

    import numpy as np
    from sqlalchemy import select
    from src import database
    from src.models.db_models import DocumentChunk

    doc = upload(client, "a.pdf", ["Prima pagina", "Seconda pagina"]).json()[0]
    assert doc["indexed"] is True

    async def load():
        async with database.SessionLocal() as db:
            rows = await db.execute(select(DocumentChunk).where(DocumentChunk.document_id == doc["id"]))
            return rows.scalars().all()

    chunks = asyncio.run(load())
    vectors = [np.frombuffer(c.embedding, dtype=np.float32) for c in chunks]
    assert len(vectors) == 2
    assert all(np.isclose(np.linalg.norm(v), 1.0) for v in vectors)


def test_embedding_failure_does_not_block_upload(client, monkeypatch):
    from src.services import embeddings

    async def broken(texts):
        raise RuntimeError("modello non disponibile")

    monkeypatch.setattr(embeddings, "embed_documents", broken)
    response = upload(client, "a.pdf", ["Testo"])
    assert response.status_code == 201
    assert response.json()[0]["indexed"] is False


def test_reindex_stale_documents(client, monkeypatch):
    import asyncio

    from src import database
    from src.services import document_service, embeddings

    async def broken(texts):
        raise RuntimeError("modello non disponibile")

    # documento caricato mentre il modello non era disponibile
    with monkeypatch.context() as m:
        m.setattr(embeddings, "embed_documents", broken)
        doc = upload(client, "a.pdf", ["Testo da indicizzare"]).json()[0]
    assert doc["indexed"] is False

    count = asyncio.run(document_service.reindex_stale_documents(database.SessionLocal))
    assert count == 1
    assert client.get(f"/api/documents/{doc['id']}").json()["indexed"] is True

    # già aggiornato: niente da fare
    assert asyncio.run(document_service.reindex_stale_documents(database.SessionLocal)) == 0
