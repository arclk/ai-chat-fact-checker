import re
from dataclasses import dataclass

from src.services.image_markers import MARKER_RE
from src.services.pdf_service import PageText

# Confini preferiti per il taglio, dal più forte al più debole
_SEPARATORS = ["\n\n", "\n", ". ", "? ", "! ", "; ", ", ", " "]


@dataclass
class Chunk:
    index: int
    page_number: int
    text: str


def _split_text(text: str, size: int, overlap: int) -> list[str]:
    """Divide il testo in pezzi di circa `size` caratteri con `overlap` caratteri
    di sovrapposizione, tagliando preferibilmente su confini di frase/paragrafo.
    I segnaposto delle immagini non vengono mai tagliati a metà."""
    text = text.strip()
    if len(text) <= size:
        return [text] if text else []

    markers = [(m.start(), m.end()) for m in MARKER_RE.finditer(text)]

    def marker_at(pos: int) -> tuple[int, int] | None:
        return next(((s, e) for s, e in markers if s < pos < e), None)

    pieces: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            window = text[start:end]
            # cerca il separatore migliore nella seconda metà della finestra
            for sep in _SEPARATORS:
                pos = window.rfind(sep, size // 2)
                if pos != -1:
                    end = start + pos + len(sep)
                    break
        # taglio dentro un segnaposto: chiudi prima dell'immagine o, se il pezzo
        # comincia con l'immagine, subito dopo
        if marker := marker_at(end):
            end = marker[0] if marker[0] > start else marker[1]
        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)
        if end >= len(text):
            break
        # riparti tornando indietro di `overlap`, allineato a inizio parola
        next_start = max(end - overlap, start + 1)
        space = text.find(" ", next_start)
        if space != -1 and space < end:
            next_start = space + 1
        # la sovrapposizione include l'immagine intera o non la include
        if marker := marker_at(next_start):
            next_start = marker[0] if marker[0] > start else marker[1]
        start = next_start
    return pieces


def chunk_pages(pages: list[PageText], size: int = 1000, overlap: int = 200) -> list[Chunk]:
    """Crea i chunk pagina per pagina così ogni chunk ha un numero di pagina preciso"""
    if overlap >= size:
        raise ValueError("overlap deve essere minore di size")

    chunks: list[Chunk] = []
    for page in pages:
        text = re.sub(r"[ \t]+", " ", page.text)
        for piece in _split_text(text, size, overlap):
            chunks.append(Chunk(index=len(chunks), page_number=page.page_number, text=piece))
    return chunks
