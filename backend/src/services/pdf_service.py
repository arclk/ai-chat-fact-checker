import logging
from dataclasses import dataclass
from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError

logger = logging.getLogger(__name__)


class PDFProcessingError(Exception):
    """Errore durante la lettura o l'estrazione di un PDF"""


@dataclass
class PageText:
    page_number: int  # 1-based
    text: str


def _normalize(text: str) -> str:
    # Rimuove spazi multipli e righe vuote ridondanti mantenendo i paragrafi
    lines = [" ".join(line.split()) for line in text.splitlines()]
    cleaned: list[str] = []
    for line in lines:
        if line or (cleaned and cleaned[-1]):
            cleaned.append(line)
    return "\n".join(cleaned).strip()


def extract_pages(data: bytes) -> list[PageText]:
    """Estrae il testo da ogni pagina di un PDF"""
    if not data.startswith(b"%PDF"):
        raise PDFProcessingError("Il file non è un PDF valido")

    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            # Tenta l'apertura con password vuota (PDF protetti solo in modifica)
            if not reader.decrypt(""):
                raise PDFProcessingError("PDF protetto da password")

        pages = []
        for idx, page in enumerate(reader.pages, start=1):
            try:
                text = page.extract_text() or ""
            except Exception as e:  # pagine corrotte non devono bloccare tutto
                logger.warning("Estrazione fallita a pagina %s: %s", idx, e)
                text = ""
            pages.append(PageText(page_number=idx, text=_normalize(text)))
        return pages
    except PdfReadError as e:
        raise PDFProcessingError(f"Impossibile leggere il PDF: {e}") from e


def full_text(pages: list[PageText]) -> str:
    return "\n\n".join(p.text for p in pages if p.text)
