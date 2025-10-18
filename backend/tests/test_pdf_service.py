import pytest

from src.services.pdf_service import extract_pages, full_text, PDFProcessingError
from tests.utils import make_pdf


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
