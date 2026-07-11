"""Ricerca ibrida: similarità semantica (embedding) + BM25 sulle parole chiave.

La parte semantica trova i passaggi pertinenti anche con parole diverse
dalla domanda; quella lessicale premia i termini esatti (nomi, codici, numeri).
"""
import math

import numpy as np

from src.services.retrieval import ScoredChunk, keyword_scores


def hybrid_search(
    query: str,
    query_vector: np.ndarray | None,
    chunks: list[dict],
    top_k: int = 5,
    semantic_weight: float = 0.75,
    min_score: float = 0.15,
) -> list[ScoredChunk]:
    """chunks: [{"text", "embedding" (np.ndarray | None), ...}]

    Il punteggio finale (0..1) combina similarità coseno e BM25; i chunk senza
    embedding (documenti non indicizzati) usano solo il punteggio lessicale."""
    if not chunks:
        return []

    lexical = np.array(keyword_scores(query, [c["text"] for c in chunks]), dtype=np.float32)
    scores = lexical.copy()

    has_vector = np.array([c.get("embedding") is not None for c in chunks])
    if query_vector is not None and has_vector.any():
        matrix = np.stack([c["embedding"] for c, ok in zip(chunks, has_vector) if ok])
        similarity = np.clip(matrix @ query_vector, 0.0, 1.0)
        scores[has_vector] = (
            semantic_weight * similarity + (1 - semantic_weight) * lexical[has_vector]
        )

    order = np.argsort(-scores, kind="stable")
    return [
        ScoredChunk(chunk=chunks[i], score=round(float(scores[i]), 4))
        for i in order[:top_k]
        if scores[i] >= min_score
    ]


def to_confidence(score: float, midpoint: float = 0.2, steepness: float = 12.0) -> float:
    """Converte il punteggio ibrido in una percentuale di pertinenza leggibile.

    I punteggi coseno domanda/passaggio sono compressi (0.25-0.5 per passaggi
    pertinenti): una logistica centrata su `midpoint` li distribuisce su 0..1
    mantenendo l'ordinamento."""
    return 1.0 / (1.0 + math.exp(-steepness * (score - midpoint)))
