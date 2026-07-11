import numpy as np

from src.services.embeddings import HashEmbeddings
from src.services.vector_search import hybrid_search

embedder = HashEmbeddings()

TEXTS = [
    "Il Colosseo è un anfiteatro romano costruito nel I secolo.",
    "La Torre Eiffel è alta 330 metri e si trova a Parigi.",
    "Il contratto prevede un preavviso di 30 giorni per il recesso.",
]


def make_chunks(with_embeddings=True):
    vectors = embedder.embed_documents(TEXTS)
    return [
        {"text": text, "page_number": i + 1, "embedding": vectors[i] if with_embeddings else None}
        for i, text in enumerate(TEXTS)
    ]


def test_semantic_ranking():
    query = "Quanto è alta la Torre Eiffel?"
    results = hybrid_search(query, embedder.embed_query(query), make_chunks(), min_score=0.0)
    assert results[0].chunk["page_number"] == 2


def test_min_score_filters_irrelevant_chunks():
    query = "preavviso recesso contratto"
    results = hybrid_search(query, embedder.embed_query(query), make_chunks(), min_score=0.3)
    assert [r.chunk["page_number"] for r in results] == [3]


def test_chunks_without_embeddings_fall_back_to_keywords():
    query = "anfiteatro romano"
    results = hybrid_search(query, embedder.embed_query(query), make_chunks(with_embeddings=False))
    assert results[0].chunk["page_number"] == 1


def test_semantic_similarity_without_shared_words():
    # vettori costruiti a mano: la query è "vicina" al secondo chunk pur senza parole in comune
    chunks = [
        {"text": "alfa", "embedding": np.array([1.0, 0.0], dtype=np.float32)},
        {"text": "beta", "embedding": np.array([0.0, 1.0], dtype=np.float32)},
    ]
    query_vector = np.array([0.1, 0.995], dtype=np.float32)
    results = hybrid_search("gamma", query_vector, chunks, min_score=0.5)
    assert [r.chunk["text"] for r in results] == ["beta"]
    assert 0.7 < results[0].score <= 0.75


def test_top_k_and_empty_input():
    query = "Torre"
    assert len(hybrid_search(query, embedder.embed_query(query), make_chunks(), top_k=1, min_score=0)) == 1
    assert hybrid_search(query, None, []) == []


def test_confidence_is_monotonic_and_bounded():
    from src.services.vector_search import to_confidence

    values = [to_confidence(s) for s in (0.0, 0.1, 0.2, 0.3, 0.5, 1.0)]
    assert values == sorted(values)
    assert all(0 < v < 1 for v in values)
    assert abs(to_confidence(0.2) - 0.5) < 1e-9
