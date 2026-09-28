from src.services.image_markers import (
    MARKER_RE,
    clean_description,
    make_marker,
    page_text,
    searchable_text,
)
from src.services.pdf_service import PageContent, PageImage

IMAGE_ID = "6f1c2b0e-3d4a-4f5b-8c9d-0e1f2a3b4c5d"


def image(index):
    return PageImage(index=index, page_number=1, data=b"", media_type="image/png", width=10, height=10)


def test_marker_keeps_description_on_one_line():
    marker = make_marker(IMAGE_ID, "Schermata [menu]\ncon il pulsante | Salva")
    match = MARKER_RE.fullmatch(marker)
    assert match.group(1) == IMAGE_ID
    assert match.group(2) == "Schermata (menu) con il pulsante / Salva"


def test_long_descriptions_are_truncated():
    text = clean_description("parola " * 300)
    assert len(text) <= 701 and text.endswith("…")


def test_page_text_puts_markers_where_the_images_are():
    page = PageContent(1, ["Passo 1", image(0), "Passo 2", image(1)])
    marker = make_marker(IMAGE_ID, "Menu principale")
    # l'immagine 1 non ha segnaposto (es. decorativa) e viene scartata
    assert page_text(page, {0: marker}).text == f"Passo 1\n{marker}\nPasso 2"


def test_searchable_text_replaces_markers_with_descriptions():
    text = f"Apri il menu.\n{make_marker(IMAGE_ID, 'Menu principale')}"
    assert searchable_text(text) == "Apri il menu.\nImmagine: Menu principale"
