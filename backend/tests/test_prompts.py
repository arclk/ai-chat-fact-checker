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
