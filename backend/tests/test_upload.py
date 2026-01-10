from tests.utils import make_pdf


def test_upload_pdf(client):
    pdf = make_pdf(["Documento di prova"])
    response = client.post(
        "/api/upload",
        files=[("files", ("prova.pdf", pdf, "application/pdf"))],
    )
    assert response.status_code == 200
    body = response.json()
    assert body[0]["filename"] == "prova.pdf"
    assert body[0]["size"] == len(pdf)


def test_upload_rejects_non_pdf(client):
    response = client.post(
        "/api/upload",
        files=[("files", ("note.txt", b"ciao", "text/plain"))],
    )
    assert response.status_code == 400


def test_upload_rejects_fake_pdf(client):
    response = client.post(
        "/api/upload",
        files=[("files", ("finto.pdf", b"non sono un pdf", "application/pdf"))],
    )
    assert response.status_code == 400


def test_delete_uploaded_file(client, tmp_upload_dir):
    pdf = make_pdf(["Da eliminare"])
    file_id = client.post(
        "/api/upload", files=[("files", ("x.pdf", pdf, "application/pdf"))]
    ).json()[0]["file_id"]
    assert len(list(tmp_upload_dir.iterdir())) == 1

    assert client.delete(f"/api/upload/{file_id}").status_code == 200
    assert list(tmp_upload_dir.iterdir()) == []
    assert client.delete(f"/api/upload/{file_id}").status_code == 404
