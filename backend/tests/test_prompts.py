from src.services.prompts import build_user_prompt, extract_citations


def test_build_prompt_without_excerpts():
    assert build_user_prompt("Ciao?", []) == "Domanda: Ciao?"


def test_build_prompt_with_excerpts():
    prompt = build_user_prompt("Quando?", [
        {"id": 1, "filename": "a.pdf", "page_number": 2, "text": "Nel 1889."},
    ])
    assert "<estratti>" in prompt
    assert "[1] (a.pdf, pagina 2)\nNel 1889." in prompt
    assert prompt.endswith("Domanda: Quando?")


def test_extract_citations_order_and_dedup():
    answer = "Vero [2]. Anche questo [1][2]. E infine [3, 1]."
    assert extract_citations(answer) == [2, 1, 3]


def test_extract_citations_none():
    assert extract_citations("Nessuna fonte.") == []


def test_image_prompt_includes_page_text():
    from src.services.prompts import IMAGE_DESCRIPTION_PROMPT, build_image_prompt

    assert build_image_prompt("") == IMAGE_DESCRIPTION_PROMPT
    prompt = build_image_prompt("Passo 3: premi Conferma")
    assert prompt.endswith("<testo_pagina>\nPasso 3: premi Conferma\n</testo_pagina>")
    assert len(build_image_prompt("parola " * 1000)) < len(IMAGE_DESCRIPTION_PROMPT) + 1600


IMG_A = "6f1c2b0e-3d4a-4f5b-8c9d-0e1f2a3b4c5d"
IMG_B = "0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d"


def image_excerpts():
    from src.services.image_markers import make_marker

    return [
        {"id": 1, "filename": "guida.pdf", "page_number": 4, "document_id": "doc-1",
         "text": f"Apri il menu.\n{make_marker(IMG_A, 'Menu principale')}"},
        {"id": 2, "filename": "guida.pdf", "page_number": 5, "document_id": "doc-1",
         "text": f"{make_marker(IMG_A, 'Menu principale')}\nPremi Salva.\n{make_marker(IMG_B, 'Pulsante Salva')}"},
    ]


def test_images_are_numbered_once_in_order():
    from src.services.prompts import number_images

    images = number_images(image_excerpts())
    assert [(i["id"], i["image_id"], i["page"]) for i in images] == [(1, IMG_A, 4), (2, IMG_B, 5)]
    assert images[1] == {
        "id": 2, "image_id": IMG_B, "document_id": "doc-1", "filename": "guida.pdf",
        "page": 5, "description": "Pulsante Salva",
    }


def test_prompt_shows_images_with_short_numbers():
    prompt = build_user_prompt("Come salvo?", image_excerpts())
    assert "Apri il menu.\n[img:1] (immagine: Menu principale)" in prompt
    assert "Premi Salva.\n[img:2] (immagine: Pulsante Salva)" in prompt
    assert IMG_A not in prompt and "[[img:" not in prompt


def test_image_references_in_answers():
    from src.services.prompts import extract_image_refs, strip_image_refs

    answer = "1. Apri il menu [1] [img:1]\n2. Premi Salva [IMG: 2] [img:1]"
    assert extract_image_refs(answer) == [1, 2]
    assert strip_image_refs(answer) == "1. Apri il menu [1]\n2. Premi Salva"
