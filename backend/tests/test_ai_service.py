from src.services.ai_service import AIService


class RecordingLLM:
    name = "recording"

    def __init__(self, answer: str):
        self.answer = answer
        self.calls = []

    async def stream(self, system, messages):
        self.calls.append(messages)
        for word in self.answer.split(" "):
            yield word + " "


FILES = [
    {"filename": "storia.pdf", "page_number": 1, "text": "Il Colosseo fu inaugurato nell'anno 80 dopo Cristo."},
    {"filename": "storia.pdf", "page_number": 2, "text": "La Torre Eiffel fu completata nel 1889 a Parigi."},
]


async def test_only_cited_excerpts_become_sources():
    llm = RecordingLLM("Fu completata nel 1889 [1].")
    answer, sources = await AIService(llm=llm).generate_response("Quando fu completata la Torre Eiffel?", FILES)

    assert answer == "Fu completata nel 1889 [1]."
    assert len(sources) == 1
    assert sources[0].id == 1
    assert sources[0].page == 2
    assert sources[0].name == "storia.pdf"


async def test_stream_response_yields_text_then_sources():
    llm = RecordingLLM("Fu completata nel 1889 [1].")
    answer = await AIService(llm=llm).stream_response("Quando fu completata la Torre Eiffel?", FILES)

    deltas = [delta async for delta in answer]
    assert len(deltas) > 1
    assert answer.text == "Fu completata nel 1889 [1]."
    assert [s.page for s in answer.sources()] == [2]


async def test_unknown_citations_are_ignored():
    llm = RecordingLLM("Risposta [7].")
    _, sources = await AIService(llm=llm).generate_response("Torre Eiffel", FILES)
    assert sources == []


async def test_history_is_sent_before_current_question():
    llm = RecordingLLM("ok")
    history = [
        {"role": "user", "content": "Ciao"},
        {"role": "assistant", "content": "Ciao! Come posso aiutarti?"},
    ]
    await AIService(llm=llm).generate_response("E il Colosseo?", FILES, history=history)

    messages = llm.calls[0]
    assert messages[:2] == history
    assert messages[2]["role"] == "user"
    assert messages[2]["content"].endswith("Domanda: E il Colosseo?")


async def test_retrieve_uses_embeddings_when_available():
    from src.services.embeddings import HashEmbeddings

    embedder = HashEmbeddings()
    vectors = embedder.embed_documents([c["text"] for c in FILES])
    chunks = [{**c, "embedding": v} for c, v in zip(FILES, vectors)]

    excerpts = await AIService(llm=RecordingLLM("")).retrieve("Torre Eiffel Parigi", chunks)
    assert excerpts[0]["page_number"] == 2
    assert [e["id"] for e in excerpts] == list(range(1, len(excerpts) + 1))


async def test_unrelated_question_gets_no_excerpts():
    llm = RecordingLLM("Non lo so.")
    _, sources = await AIService(llm=llm).generate_response("ricetta della carbonara", FILES)
    assert sources == []
    assert "<estratti>" not in llm.calls[0][-1]["content"]


async def test_follow_up_question_uses_previous_question():
    chunks = [
        {"filename": "contratto.pdf", "page_number": 3, "text": "Il canone di locazione è di 12.000 euro annui."},
        {"filename": "contratto.pdf", "page_number": 5, "text": "Il recesso richiede un preavviso di sei mesi."},
    ]
    service = AIService(llm=RecordingLLM(""))

    assert await service.retrieve("E quanto costa?", chunks) == []

    excerpts = await service.retrieve(
        "E quanto costa?", chunks, previous_question="Parlami del canone di locazione"
    )
    assert excerpts[0]["page_number"] == 3
