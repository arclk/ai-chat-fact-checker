from src.services.ai_service import AIService
from src.services.chunking import Chunk


class RecordingLLM:
    name = "recording"

    def __init__(self, answer: str):
        self.answer = answer
        self.calls = []

    async def complete(self, system, messages):
        self.calls.append(messages)
        return self.answer


FILES = [{
    "filename": "storia.pdf",
    "chunks": [
        Chunk(0, 1, "Il Colosseo fu inaugurato nell'anno 80 dopo Cristo."),
        Chunk(1, 2, "La Torre Eiffel fu completata nel 1889 a Parigi."),
    ],
}]


async def test_only_cited_excerpts_become_sources():
    llm = RecordingLLM("Fu completata nel 1889 [1].")
    answer, sources = await AIService(llm=llm).generate_response("Quando fu completata la Torre Eiffel?", FILES)

    assert answer == "Fu completata nel 1889 [1]."
    assert len(sources) == 1
    assert sources[0].id == 1
    assert sources[0].page == 2
    assert sources[0].name == "storia.pdf"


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
