"""Calcolo degli embedding per la ricerca semantica.

Provider disponibili:
- local: modello multilingue eseguito in locale con fastembed (ONNX, niente API key)
- hash:  embedding lessicale deterministico (feature hashing), per test e ambienti offline
"""
import asyncio
import hashlib
import logging
import math
from collections import Counter
from functools import lru_cache
from typing import Protocol

import numpy as np

from src.config import settings
from src.services.retrieval import tokenize

logger = logging.getLogger(__name__)


def normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (vectors / norms).astype(np.float32)


class EmbeddingProvider(Protocol):
    name: str
    dim: int

    def embed_documents(self, texts: list[str]) -> np.ndarray: ...

    def embed_query(self, text: str) -> np.ndarray: ...


class LocalEmbeddings:
    """Modello sentence-transformers eseguito con fastembed (caricato al primo uso)"""

    def __init__(self, model_name: str, cache_dir: str | None = None):
        self.name = model_name
        self.cache_dir = cache_dir
        self._model = None
        self.dim = 0

    @property
    def model(self):
        if self._model is None:
            from fastembed import TextEmbedding

            logger.info("Caricamento modello di embedding %s", self.name)
            self._model = TextEmbedding(model_name=self.name, cache_dir=self.cache_dir)
        return self._model

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim or 1), dtype=np.float32)
        vectors = normalize(np.array(list(self.model.passage_embed(texts, batch_size=32))))
        self.dim = vectors.shape[1]
        return vectors

    def embed_query(self, text: str) -> np.ndarray:
        vector = normalize(np.array(list(self.model.query_embed(text))))[0]
        self.dim = vector.shape[0]
        return vector


class HashEmbeddings:
    """Bag-of-words con feature hashing: nessun download, utile per test e demo"""

    def __init__(self, dim: int = 512):
        self.name = f"hash-{dim}"
        self.dim = dim

    def _vector(self, text: str) -> np.ndarray:
        vector = np.zeros(self.dim, dtype=np.float32)
        for token, count in Counter(tokenize(text)).items():
            digest = hashlib.blake2b(token.encode(), digest_size=8).digest()
            index = int.from_bytes(digest[:4], "little") % self.dim
            sign = 1.0 if digest[4] & 1 else -1.0
            vector[index] += sign * (1 + math.log(count))
        return vector

    def embed_documents(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        return normalize(np.stack([self._vector(t) for t in texts]))

    def embed_query(self, text: str) -> np.ndarray:
        return normalize(self._vector(text)[None, :])[0]


@lru_cache
def get_embedder() -> EmbeddingProvider:
    if settings.EMBEDDING_PROVIDER == "hash":
        return HashEmbeddings()
    cache_dir = settings.EMBEDDING_CACHE_DIR or settings.DATA_DIR / "models"
    return LocalEmbeddings(settings.EMBEDDING_MODEL, cache_dir=str(cache_dir))


# Il calcolo è CPU-bound: lo eseguiamo in un thread per non bloccare l'event loop

async def embed_documents(texts: list[str]) -> np.ndarray:
    return await asyncio.to_thread(get_embedder().embed_documents, texts)


async def embed_query(text: str) -> np.ndarray:
    return await asyncio.to_thread(get_embedder().embed_query, text)
