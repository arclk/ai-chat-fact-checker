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
    answer, sources, _ = await AIService(llm=llm).generate_response("Quando fu completata la Torre Eiffel?", FILES)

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
    _, sources, _ = await AIService(llm=llm).generate_response("Torre Eiffel", FILES)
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
    _, sources, _ = await AIService(llm=llm).generate_response("ricetta della carbonara", FILES)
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



def guide_chunks():
    from src.services.image_markers import make_marker

    return [
        {"filename": "guida.pdf", "page_number": 3, "document_id": "doc-1",
         "text": "Per esportare il report apri il menu File. "
                 + make_marker("6f1c2b0e-3d4a-4f5b-8c9d-0e1f2a3b4c5d", "Menu File con la voce Esporta")},
    ]


async def test_answer_images_are_resolved_from_the_excerpts():
    llm = RecordingLLM("1. Apri il menu File [1] [img:1]\n2. Scegli Esporta [img:7]")
    answer = await AIService(llm=llm).stream_response("Come esporto il report?", guide_chunks())
    assert [i.id for i in answer.available_images] == [1]
    async for _ in answer:
        pass

    [image] = answer.images()  # [img:7] non esiste e viene ignorata
    assert image.image_id == "6f1c2b0e-3d4a-4f5b-8c9d-0e1f2a3b4c5d"
    assert (image.filename, image.page, image.document_id) == ("guida.pdf", 3, "doc-1")
    assert image.description == "Menu File con la voce Esporta"
    assert "[img:1] (immagine: Menu File con la voce Esporta)" in llm.calls[0][-1]["content"]


async def test_image_numbers_of_previous_answers_are_not_sent_again():
    llm = RecordingLLM("ok")
    history = [
        {"role": "user", "content": "Come esporto il report?"},
        {"role": "assistant", "content": "Apri il menu File [1] [img:1]"},
    ]
    await AIService(llm=llm).generate_response("E poi?", guide_chunks(), history=history)
    assert llm.calls[0][1]["content"] == "Apri il menu File [1]"
