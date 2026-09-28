import asyncio

import pytest
from sqlalchemy import select

from src import database
from src.models.db_models import DocumentChunk, DocumentImage
from src.services.llm import LLMError
from src.services.llm.mock import MockProvider
from tests.conftest import auth_headers
from tests.utils import make_pdf_with_images, make_png

SCREENSHOT = make_png(gray=200)


def upload(client, pages, name="manuale.pdf"):
    pdf = make_pdf_with_images(pages)
    response = client.post("/api/documents", files=[("files", (name, pdf, "application/pdf"))])
    assert response.status_code == 201
    return response.json()[0]


def stored(model, document_id):
    async def load():
        async with database.SessionLocal() as db:
            rows = await db.execute(select(model).where(model.document_id == document_id))
            return rows.scalars().all()

    return asyncio.run(load())


@pytest.fixture
def descriptions(monkeypatch):
    """Il modello demo descrive le immagini con il testo indicato e registra i prompt"""
    calls = []

    def configure(answer):
        async def describe_image(self, image, media_type, prompt):
            calls.append({"image": image, "media_type": media_type, "prompt": prompt})
            if isinstance(answer, Exception):
                raise answer
            return answer

        monkeypatch.setattr(MockProvider, "describe_image", describe_image)
        return calls

    return configure


def test_images_are_described_and_placed_in_the_text(client, descriptions):
    calls = descriptions("Schermata del menu Impostazioni con il pulsante Salva evidenziato.")
    doc = upload(client, [["Passo 1: apri le impostazioni", SCREENSHOT, "Passo 2: premi Salva"]])
    assert doc["image_count"] == 1

    # il modello riceve l'immagine e il testo della pagina come contesto
    assert calls[0]["image"] == SCREENSHOT and calls[0]["media_type"] == "image/png"
    assert "Passo 1: apri le impostazioni" in calls[0]["prompt"]

    [image] = stored(DocumentImage, doc["id"])
    assert image.page_number == 1
    assert image.description.startswith("Schermata del menu Impostazioni")

    [chunk] = stored(DocumentChunk, doc["id"])
    marker = f"[[img:{image.id}|{image.description}]]"
    assert chunk.text.index("Passo 1") < chunk.text.index(marker) < chunk.text.index("Passo 2")


def test_decorative_images_are_dropped(client, descriptions):
    descriptions("DECORATIVA")
    doc = upload(client, [["Introduzione", SCREENSHOT]])
    assert doc["image_count"] == 0
    assert "[[img:" not in stored(DocumentChunk, doc["id"])[0].text


def test_images_without_description_get_a_generic_one(client, descriptions):
    descriptions(LLMError("Servizio non disponibile", 503))
    doc = upload(client, [["Testo"], ["Altro testo", SCREENSHOT]])
    [image] = stored(DocumentImage, doc["id"])
    assert image.description == "Immagine a pagina 2"


def test_image_extraction_can_be_disabled(client, monkeypatch):
    from src.config import settings

    monkeypatch.setattr(settings, "IMAGE_EXTRACTION", False)
    assert upload(client, [["Testo", SCREENSHOT]])["image_count"] == 0


def test_image_endpoint_serves_the_file_to_the_owner_only(anon_client):
    alice = auth_headers(anon_client, "alice@example.com")
    bob = auth_headers(anon_client, "bob@example.com")
    pdf = make_pdf_with_images([["Testo", SCREENSHOT]])
    doc = anon_client.post(
        "/api/documents", files=[("files", ("a.pdf", pdf, "application/pdf"))], headers=alice
    ).json()[0]
    [image] = stored(DocumentImage, doc["id"])
    url = f"/api/documents/{doc['id']}/images/{image.id}"

    response = anon_client.get(url, headers=alice)
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.content == SCREENSHOT

    assert anon_client.get(url, headers=bob).status_code == 404
    assert anon_client.get(f"/api/documents/{doc['id']}/images/altro", headers=alice).status_code == 404


def test_listed_documents_report_their_images(client):
    upload(client, [["Testo", SCREENSHOT, make_png(gray=60)]])
    assert client.get("/api/documents").json()[0]["image_count"] == 2


def test_deleting_a_document_removes_its_images(client, tmp_upload_dir):
    doc = upload(client, [["Testo", SCREENSHOT]])
    images_dir = tmp_upload_dir / "images"
    assert len(list(images_dir.iterdir())) == 1

    assert client.delete(f"/api/documents/{doc['id']}").status_code == 204
    assert list(images_dir.iterdir()) == []
    assert stored(DocumentImage, doc["id"]) == []
