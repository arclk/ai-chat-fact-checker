"""Segnaposto delle immagini nel testo dei documenti.

Nel testo dei chunk ogni immagine è rappresentata, nel punto in cui compare nella
pagina, da `[[img:<id>|<descrizione>]]`. La descrizione resta nel testo così
l'immagine viene trovata anche dalla ricerca semantica e per parole chiave."""

import re

from src.services.pdf_service import PageContent, PageText

MARKER_RE = re.compile(r"\[\[img:([0-9a-f-]+)\|([^\]]*)\]\]")

MAX_DESCRIPTION_LENGTH = 700


def clean_description(description: str) -> str:
    """Una riga, senza i caratteri che chiudono il segnaposto, di lunghezza limitata"""
    text = " ".join(description.split())
    text = text.replace("[", "(").replace("]", ")").replace("|", "/")
    if len(text) > MAX_DESCRIPTION_LENGTH:
        text = text[:MAX_DESCRIPTION_LENGTH].rsplit(" ", 1)[0].rstrip(" ,;:.") + "…"
    return text


def make_marker(image_id: str, description: str) -> str:
    return f"[[img:{image_id}|{clean_description(description)}]]"


def page_text(page: PageContent, markers: dict[int, str]) -> PageText:
    """Testo della pagina con i segnaposto delle immagini al loro posto.
    markers: indice dell'immagine -> segnaposto; le immagini assenti sono scartate."""
    parts = []
    for element in page.elements:
        if isinstance(element, str):
            parts.append(element)
        elif element.index in markers:
            parts.append(markers[element.index])
    return PageText(page_number=page.page_number, text=PageContent(0, parts).text)


def searchable_text(text: str) -> str:
    """Testo per la ricerca e per il wiki: il segnaposto diventa 'Immagine: descrizione'"""
    return MARKER_RE.sub(lambda m: f"Immagine: {m.group(2)}", text)


def without_markers(text: str) -> str:
    return MARKER_RE.sub("", text)
