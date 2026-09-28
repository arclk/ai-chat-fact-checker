import logging
from dataclasses import dataclass, field

import pymupdf

logger = logging.getLogger(__name__)

# Formati che le API di Claude e i browser accettano così come sono
_DIRECT_FORMATS = {"png": "image/png", "jpeg": "image/jpeg", "jpg": "image/jpeg"}
# Le API accettano immagini fino a 5 MB in base64 (~3.7 MB di dati)
_MAX_IMAGE_BYTES = 3_500_000
# Un'immagine mostrata più piccola di così nella pagina (in punti) è un'icona o un fregio
_MIN_DISPLAY_SIZE = 24


class PDFProcessingError(Exception):
    """Errore durante la lettura o l'estrazione di un PDF"""


@dataclass
class PageText:
    page_number: int  # 1-based
    text: str


@dataclass
class PageImage:
    """Immagine di una pagina in un formato pronto per il modello e per il browser"""

    index: int  # progressivo nel documento
    page_number: int
    data: bytes
    media_type: str  # image/png | image/jpeg
    width: int
    height: int

    @property
    def extension(self) -> str:
        return "png" if self.media_type == "image/png" else "jpg"


@dataclass
class PageContent:
    page_number: int  # 1-based
    # Blocchi di testo e immagini nell'ordine di lettura (dall'alto verso il basso)
    elements: list[str | PageImage] = field(default_factory=list)

    @property
    def text(self) -> str:
        return _normalize("\n".join(e for e in self.elements if isinstance(e, str)))

    @property
    def images(self) -> list[PageImage]:
        return [e for e in self.elements if isinstance(e, PageImage)]


def _normalize(text: str) -> str:
    # Rimuove spazi multipli e righe vuote ridondanti mantenendo i paragrafi
    lines = [" ".join(line.split()) for line in text.splitlines()]
    cleaned: list[str] = []
    for line in lines:
        if line or (cleaned and cleaned[-1]):
            cleaned.append(line)
    return "\n".join(cleaned).strip()


def _image_bytes(doc: pymupdf.Document, xref: int, smask: int) -> tuple[bytes, str, int, int]:
    """Dati dell'immagine come PNG o JPEG. Gli altri formati (JPEG 2000, JBIG2, CMYK,
    immagini con maschera di trasparenza) vengono convertiti in PNG."""
    info = doc.extract_image(xref)
    ext = info["ext"].lower()
    if (
        ext in _DIRECT_FORMATS
        and not smask
        and info.get("colorspace") in (1, 3)
        and len(info["image"]) <= _MAX_IMAGE_BYTES
    ):
        return info["image"], _DIRECT_FORMATS[ext], info["width"], info["height"]

    pix = pymupdf.Pixmap(doc, xref)
    if pix.n - pix.alpha >= 4:  # CMYK e simili
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    if smask:
        try:
            pix = pymupdf.Pixmap(pix, pymupdf.Pixmap(doc, smask))
        except Exception:  # maschera non applicabile: teniamo l'immagine senza trasparenza
            pass
    data = pix.tobytes("png")
    while len(data) > _MAX_IMAGE_BYTES and min(pix.width, pix.height) > 200:
        pix.shrink(1)  # dimezza i lati
        data = pix.tobytes("png")
    return data, "image/png", pix.width, pix.height


def _page_elements(
    doc: pymupdf.Document,
    page: pymupdf.Page,
    page_number: int,
    seen_xrefs: set[int],
    images: list[PageImage],
    max_images: int,
    min_image_size: int,
) -> list[str | PageImage]:
    positioned: list[tuple[float, float, str | PageImage]] = []

    for x0, y0, _x1, _y1, text, _no, block_type in page.get_text("blocks"):
        if block_type == 0 and text.strip():
            positioned.append((y0, x0, text))

    for xref, smask, width, height, *_ in page.get_images(full=True):
        # Loghi e intestazioni ripetuti su ogni pagina contano una volta sola
        if xref in seen_xrefs or len(images) >= max_images:
            continue
        seen_xrefs.add(xref)
        if width < min_image_size or height < min_image_size:
            continue
        rects = page.get_image_rects(xref)
        if not rects:  # non disegnata nella pagina (maschere, pattern)
            continue
        rect = rects[0]
        if rect.width < _MIN_DISPLAY_SIZE or rect.height < _MIN_DISPLAY_SIZE:
            continue
        try:
            data, media_type, width, height = _image_bytes(doc, xref, smask)
        except Exception as e:
            logger.warning("Immagine %s a pagina %s non estraibile: %s", xref, page_number, e)
            continue
        image = PageImage(
            index=len(images),
            page_number=page_number,
            data=data,
            media_type=media_type,
            width=width,
            height=height,
        )
        images.append(image)
        positioned.append((rect.y0, rect.x0, image))

    positioned.sort(key=lambda item: (item[0], item[1]))
    return [element for _y, _x, element in positioned]


def extract_pages(
    data: bytes,
    with_images: bool = True,
    max_images: int = 40,
    min_image_size: int = 64,
) -> list[PageContent]:
    """Estrae testo e immagini da ogni pagina di un PDF, nell'ordine di lettura.

    Le immagini più piccole di `min_image_size` pixel sono scartate (icone, elenchi
    puntati, linee) e oltre `max_images` per documento non ne vengono estratte altre."""
    if not data.startswith(b"%PDF"):
        raise PDFProcessingError("Il file non è un PDF valido")

    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as e:
        raise PDFProcessingError(f"Impossibile leggere il PDF: {e}") from e

    with doc:
        # Tenta l'apertura con password vuota (PDF protetti solo in modifica)
        if doc.needs_pass and not doc.authenticate(""):
            raise PDFProcessingError("PDF protetto da password")

        pages: list[PageContent] = []
        images: list[PageImage] = []
        seen_xrefs: set[int] = set()
        limit = max_images if with_images else 0
        for index, page in enumerate(doc, start=1):
            try:
                elements = _page_elements(
                    doc, page, index, seen_xrefs, images, limit, min_image_size
                )
            except Exception as e:  # pagine corrotte non devono bloccare tutto
                logger.warning("Estrazione fallita a pagina %s: %s", index, e)
                elements = []
            pages.append(PageContent(page_number=index, elements=elements))

        if with_images and len(images) >= max_images:
            logger.info("Raggiunto il limite di %d immagini per documento", max_images)
        return pages


def full_text(pages: list[PageContent] | list[PageText]) -> str:
    return "\n\n".join(p.text for p in pages if p.text)
