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


def test_image_markers_are_never_split():
    from src.services.image_markers import MARKER_RE, make_marker

    marker = make_marker("6f1c2b0e-3d4a-4f5b-8c9d-0e1f2a3b4c5d", "Schermata del menu principale. " * 8)
    text = "Frase introduttiva del capitolo. " * 7 + marker + " Frase conclusiva del capitolo." * 8
    chunks = chunk_pages([PageText(1, text)], size=300, overlap=60)

    assert len(chunks) > 2
    for chunk in chunks:
        assert chunk.text.count("[[img:") == len(MARKER_RE.findall(chunk.text))
    assert any(marker in chunk.text for chunk in chunks)
