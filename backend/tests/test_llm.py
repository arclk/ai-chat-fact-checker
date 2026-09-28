from types import SimpleNamespace

import pytest

from src.services.llm.base import LLMError
from src.services.llm.claude import TRUNCATED_NOTE, ClaudeProvider
from src.services.llm.mock import MockProvider
from src.services.prompts import build_user_prompt


class FakeStream:
    """Imita il context manager restituito da client.beta.messages.stream()"""

    def __init__(self, texts, stop_reason, error):
        self.texts = texts
        self.stop_reason = stop_reason
        self.error = error

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        return False

    @property
    def text_stream(self):
        return self._texts()

    async def _texts(self):
        for text in self.texts:
            yield text
        if self.error:
            raise self.error

    async def get_final_message(self):
        return SimpleNamespace(stop_reason=self.stop_reason)


class FakeMessages:
    def __init__(self, texts, stop_reason, error):
        self.texts = texts
        self.stop_reason = stop_reason
        self.error = error
        self.calls = []

    def stream(self, **kwargs):
        self.calls.append(kwargs)
        return FakeStream(self.texts, self.stop_reason, self.error)

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.error:
            raise self.error
        return SimpleNamespace(
            stop_reason=self.stop_reason,
            content=[SimpleNamespace(type="text", text=t) for t in self.texts],
        )


def make_provider(texts=(), stop_reason="end_turn", error=None, **kwargs):
    provider = ClaudeProvider(model="claude-opus-5-5", api_key="test-key", **kwargs)
    fake = FakeMessages(texts, stop_reason, error)
    provider.client = SimpleNamespace(messages=fake, beta=SimpleNamespace(messages=fake))
    return provider, fake


async def collect(provider, content="x"):
    return [text async for text in provider.stream("system", [{"role": "user", "content": content}])]


async def test_claude_provider_streams_text():
    provider, fake = make_provider(["Parigi ", "[1]"])
    assert await collect(provider, "Dove?") == ["Parigi ", "[1]"]

    call = fake.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["fallbacks"] == "default"
    assert call["output_config"] == {"effort": "medium"}
    assert call["system"][0]["cache_control"] == {"type": "ephemeral"}


async def test_claude_provider_without_fallback():
    provider, fake = make_provider(["ok"], refusal_fallback=False)
    await collect(provider)
    assert "fallbacks" not in fake.calls[0]
    assert "betas" not in fake.calls[0]


async def test_claude_provider_refusal():
    provider, _ = make_provider(["Non "], stop_reason="refusal")
    with pytest.raises(LLMError) as exc:
        await collect(provider)
    assert exc.value.status_code == 422


async def test_claude_provider_marks_truncated_answers():
    provider, _ = make_provider(["Inizio della risposta"], stop_reason="max_tokens")
    assert await collect(provider) == ["Inizio della risposta", TRUNCATED_NOTE]


async def test_claude_provider_maps_errors_during_the_stream():
    import anthropic
    import httpx2

    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    provider, _ = make_provider(["Inizio"], error=anthropic.APIConnectionError(request=request))
    with pytest.raises(LLMError) as exc:
        await collect(provider)
    assert exc.value.status_code == 503


async def test_claude_provider_describes_images():
    import base64

    provider, fake = make_provider(["Schermata del menu ", "principale."], image_model="claude-haiku-5-5")
    text = await provider.describe_image(b"\x89PNG...", "image/png", "Descrivi l'immagine")
    assert text == "Schermata del menu principale."

    call = fake.calls[0]
    assert call["model"] == "claude-haiku-5-5"
    assert call["output_config"] == {"effort": "low"}
    image, prompt = call["messages"][0]["content"]
    assert image["source"] == {
        "type": "base64",
        "media_type": "image/png",
        "data": base64.standard_b64encode(b"\x89PNG...").decode(),
    }
    assert prompt == {"type": "text", "text": "Descrivi l'immagine"}


async def test_claude_image_description_defaults_and_refusal():
    provider, fake = make_provider(["Non posso"], stop_reason="refusal", image_effort=None)
    assert await provider.describe_image(b"x", "image/jpeg", "Descrivi") == ""
    assert fake.calls[0]["model"] == "claude-opus-5-5"
    assert "output_config" not in fake.calls[0]


async def test_mock_provider_cites_excerpts():
    prompt = build_user_prompt("Quanto è alta la torre?", [
        {"id": 1, "filename": "a.pdf", "page_number": 1, "text": "Altro testo. La torre è alta 330 metri."},
    ])
    pieces = [p async for p in MockProvider().stream("system", [{"role": "user", "content": prompt}])]
    assert len(pieces) > 1
    assert "- La torre è alta 330 metri. [1]" in "".join(pieces)


def test_mock_sentence_split_keeps_abbreviations():
    from src.services.llm.mock import _sentences

    text = "Art. 2 - Il conduttore può recedere. Il preavviso è di sei mesi.\nNuova riga"
    assert _sentences(text) == [
        "Art. 2 - Il conduttore può recedere.",
        "Il preavviso è di sei mesi.",
        "Nuova riga",
    ]
