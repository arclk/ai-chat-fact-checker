import numpy as np

from src.services.embeddings import HashEmbeddings, embed_documents, embed_query, get_embedder


def test_hash_embeddings_are_normalized_and_deterministic():
    embedder = HashEmbeddings(dim=128)
    a = embedder.embed_documents(["La Torre Eiffel è a Parigi", "Testo diverso"])
    b = embedder.embed_documents(["La Torre Eiffel è a Parigi"])

    assert a.shape == (2, 128)
    assert a.dtype == np.float32
    assert np.allclose(np.linalg.norm(a, axis=1), 1.0)
    assert np.allclose(a[0], b[0])


def test_hash_embeddings_rank_related_text_higher():
    embedder = HashEmbeddings()
    query = embedder.embed_query("altezza della Torre Eiffel")
    docs = embedder.embed_documents([
        "Il Colosseo è un anfiteatro romano.",
        "L'altezza della Torre Eiffel è di 330 metri.",
    ])
    scores = docs @ query
    assert scores[1] > scores[0]


def test_empty_input():
    assert HashEmbeddings(dim=64).embed_documents([]).shape == (0, 64)


async def test_async_helpers_use_configured_provider():
    assert get_embedder().name.startswith("hash")
    vectors = await embed_documents(["uno", "due"])
    query = await embed_query("uno")
    assert vectors.shape[1] == query.shape[0]
