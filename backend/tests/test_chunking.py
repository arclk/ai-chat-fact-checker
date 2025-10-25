import pytest

from src.services.chunking import chunk_pages
from src.services.pdf_service import PageText


def _sentences(n: int) -> str:
    return " ".join(f"Questa è la frase numero {i} del documento." for i in range(n))


def test_short_page_is_single_chunk():
    chunks = chunk_pages([PageText(1, "Testo breve.")], size=100, overlap=20)
    assert len(chunks) == 1
    assert chunks[0].page_number == 1
    assert chunks[0].text == "Testo breve."


def test_long_page_is_split_with_overlap():
    text = _sentences(40)
    chunks = chunk_pages([PageText(3, text)], size=300, overlap=60)

    assert len(chunks) > 1
    assert all(len(c.text) <= 300 for c in chunks)
    assert all(c.page_number == 3 for c in chunks)
    # chunk consecutivi condividono del testo
    for a, b in zip(chunks, chunks[1:]):
        assert a.text[-20:].split()[-1] in b.text
    # nessuna parte del testo va persa
    assert chunks[-1].text.endswith("documento.")


def test_chunks_keep_page_numbers_and_indexes():
    pages = [PageText(1, _sentences(20)), PageText(2, ""), PageText(3, "Ultima pagina.")]
    chunks = chunk_pages(pages, size=200, overlap=40)

    assert [c.index for c in chunks] == list(range(len(chunks)))
    assert {c.page_number for c in chunks} == {1, 3}


def test_invalid_overlap():
    with pytest.raises(ValueError):
        chunk_pages([PageText(1, "x")], size=100, overlap=100)
