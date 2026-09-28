import asyncio
import logging
import uuid
from dataclasses import dataclass
from pathlib import Path

import aiofiles

from src.config import settings
from src.models.db_models import DocumentImage
from src.services.image_markers import clean_description, make_marker
from src.services.llm import get_llm
from src.services.pdf_service import PageContent, PageImage
from src.services.prompts import DECORATIVE, build_image_prompt

logger = logging.getLogger(__name__)


@dataclass
class PreparedImage:
    """Immagine descritta e pronta da salvare insieme al documento"""

    record: DocumentImage
    data: bytes

    @property
    def marker(self) -> str:
        return make_marker(self.record.id, self.record.description)


def images_dir() -> Path:
    return settings.UPLOAD_DIR / "images"


def _fallback_description(image: PageImage) -> str:
    return f"Immagine a pagina {image.page_number}"


async def describe_images(pages: list[PageContent]) -> dict[int, str | None]:
    """Descrizione di ogni immagine dei documenti, per indice; None se decorativa.

    Le immagini vengono descritte in parallelo (fino a IMAGE_DESCRIPTION_CONCURRENCY)
    usando il testo della pagina come contesto. Se il modello non risponde l'immagine
    resta, con una descrizione generica: il caricamento non deve fallire per questo."""
    llm = get_llm()
    semaphore = asyncio.Semaphore(max(1, settings.IMAGE_DESCRIPTION_CONCURRENCY))

    async def describe(page: PageContent, image: PageImage) -> tuple[int, str | None]:
        async with semaphore:
            try:
                text = await llm.describe_image(
                    image.data, image.media_type, build_image_prompt(page.text)
                )
            except Exception as e:
                logger.warning(
                    "Descrizione dell'immagine %d (pagina %d) non riuscita: %s",
                    image.index, image.page_number, e,
                )
                text = ""
        text = clean_description(text)
        if text.upper().startswith(DECORATIVE):
            return image.index, None
        return image.index, text or _fallback_description(image)

    results = await asyncio.gather(*(describe(p, img) for p in pages for img in p.images))
    return dict(results)


async def prepare_images(pages: list[PageContent]) -> list[PreparedImage]:
    """Descrive le immagini estratte e crea i record da salvare (senza le decorative)"""
    descriptions = await describe_images(pages)
    prepared = []
    for page in pages:
        for image in page.images:
            description = descriptions.get(image.index)
            if description is None:
                continue
            image_id = str(uuid.uuid4())
            record = DocumentImage(
                id=image_id,
                page_number=image.page_number,
                position=image.index,
                media_type=image.media_type,
                width=image.width,
                height=image.height,
                stored_path=str(images_dir() / f"{image_id}.{image.extension}"),
                description=description,
            )
            prepared.append(PreparedImage(record=record, data=image.data))
    if prepared:
        logger.info("%d immagini descritte", len(prepared))
    return prepared


async def save_files(images: list[PreparedImage]) -> None:
    if images:
        images_dir().mkdir(parents=True, exist_ok=True)
    for image in images:
        async with aiofiles.open(image.record.stored_path, "wb") as f:
            await f.write(image.data)


def delete_files(paths: list[str]) -> None:
    for path in paths:
        Path(path).unlink(missing_ok=True)
