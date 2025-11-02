from src.services.retrieval import keyword_search, tokenize


CHUNKS = [
    {"text": "La Torre Eiffel è alta 330 metri e si trova a Parigi.", "page_number": 1},
    {"text": "Il Colosseo è un anfiteatro romano costruito nel I secolo.", "page_number": 2},
    {"text": "Parigi è la capitale della Francia.", "page_number": 3},
]


def test_tokenize_removes_stopwords():
    assert tokenize("Quanto è alta la Torre Eiffel?") == ["alta", "torre", "eiffel"]


def test_keyword_search_ranks_relevant_chunk_first():
    results = keyword_search("Quanto è alta la Torre Eiffel?", CHUNKS, top_k=3)
    assert results[0].chunk["page_number"] == 1
    assert 0 < results[0].score <= 1


def test_keyword_search_ignores_unrelated_chunks():
    results = keyword_search("anfiteatro romano", CHUNKS)
    assert [r.chunk["page_number"] for r in results] == [2]


def test_keyword_search_empty_query():
    assert keyword_search("il la di", CHUNKS) == []
