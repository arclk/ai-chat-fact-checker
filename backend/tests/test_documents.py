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


def test_without_a_model_documents_use_keyword_search(client):
    # in modalità demo il wiki non si può costruire: resta la ricerca per parole chiave
    doc = upload(client, "a.pdf", ["Prima pagina", "Seconda pagina"]).json()[0]
    assert doc["index_status"] == "keywords"
