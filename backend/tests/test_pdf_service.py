import pytest

from src.services.pdf_service import PDFProcessingError, PageImage, extract_pages, full_text
from tests.utils import make_pdf, make_pdf_with_images, make_png


def test_extract_pages_returns_text_per_page():
    data = make_pdf(["La Torre Eiffel si trova a Parigi.", "Fu completata nel 1889."])
    pages = extract_pages(data)

    assert [p.page_number for p in pages] == [1, 2]
    assert "Torre Eiffel" in pages[0].text
    assert "1889" in pages[1].text


def test_full_text_joins_pages():
    pages = extract_pages(make_pdf(["Prima pagina", "Seconda pagina"]))
    text = full_text(pages)
    assert "Prima pagina" in text and "Seconda pagina" in text


def test_invalid_pdf_raises():
    with pytest.raises(PDFProcessingError):
        extract_pages(b"questo non e un pdf")


def test_images_are_placed_between_text_in_reading_order():
    data = make_pdf_with_images([["Passo 1: apri il menu", make_png(), "Passo 2: conferma"]])
    [page] = extract_pages(data)

    kinds = [type(e).__name__ for e in page.elements]
    assert kinds == ["str", "PageImage", "str"]
    image = page.images[0]
    assert image.page_number == 1
    assert image.media_type == "image/png"
    assert (image.width, image.height) == (160, 100)
    assert image.data.startswith(b"\x89PNG")
    # il testo della pagina non contiene le immagini
    assert page.text == "Passo 1: apri il menu\n\nPasso 2: conferma"


def test_small_images_are_skipped():
    data = make_pdf_with_images([["Elenco", make_png(16, 16)]])
    assert extract_pages(data)[0].images == []


def test_repeated_image_is_extracted_once():
    logo = make_png(gray=90)
    data = make_pdf_with_images([[logo, "Pagina uno"], [logo, "Pagina due"]])
    pages = extract_pages(data)
    assert [len(p.images) for p in pages] == [1, 0]


def test_image_limit_and_disabled_images():
    data = make_pdf_with_images([[make_png(gray=g) for g in (40, 80, 120)]])
    assert len(extract_pages(data, max_images=2)[0].images) == 2
    assert extract_pages(data, with_images=False)[0].images == []


def test_images_are_numbered_across_the_document():
    data = make_pdf_with_images([[make_png(gray=10)], [make_png(gray=20), make_png(gray=30)]])
    images = [img for page in extract_pages(data) for img in page.images]
    assert [(i.index, i.page_number) for i in images] == [(0, 1), (1, 2), (2, 2)]
    assert all(isinstance(i, PageImage) for i in images)
