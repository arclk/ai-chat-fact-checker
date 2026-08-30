from types import SimpleNamespace

import pytest

from src.services.llm.base import LLMError
from src.services.llm.claude import ClaudeProvider
from src.services.llm.mock import MockProvider
from src.services.prompts import build_user_prompt


class FakeMessages:
    def __init__(self, response):
        self.response = response
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.response


def make_provider(response, **kwargs):
    provider = ClaudeProvider(model="claude-opus-5-5", api_key="test-key", **kwargs)
    fake = FakeMessages(response)
    provider.client = SimpleNamespace(beta=SimpleNamespace(messages=fake))
    return provider, fake


async def test_claude_provider_joins_text_blocks():
    response = SimpleNamespace(
        stop_reason="end_turn",
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text="Parigi "),
            SimpleNamespace(type="text", text="[1]"),
        ],
    )
    provider, fake = make_provider(response)
    text = await provider.complete("system", [{"role": "user", "content": "Dove?"}])

    assert text == "Parigi [1]"
    call = fake.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["fallbacks"] == "default"
    assert call["output_config"] == {"effort": "medium"}
    assert call["system"][0]["cache_control"] == {"type": "ephemeral"}


async def test_claude_provider_without_fallback():
    response = SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text="ok")])
    provider, fake = make_provider(response, refusal_fallback=False)
    await provider.complete("system", [{"role": "user", "content": "x"}])
    assert "fallbacks" not in fake.calls[0]


async def test_claude_provider_refusal():
    response = SimpleNamespace(stop_reason="refusal", content=[])
    provider, _ = make_provider(response)
    with pytest.raises(LLMError) as exc:
        await provider.complete("system", [{"role": "user", "content": "x"}])
    assert exc.value.status_code == 422


async def test_mock_provider_cites_excerpts():
    prompt = build_user_prompt("Quanto è alta la torre?", [
        {"id": 1, "filename": "a.pdf", "page_number": 1, "text": "Altro testo. La torre è alta 330 metri."},
    ])
    answer = await MockProvider().complete("system", [{"role": "user", "content": prompt}])
    assert "- La torre è alta 330 metri. [1]" in answer


def test_mock_sentence_split_keeps_abbreviations():
    from src.services.llm.mock import _sentences

    text = "Art. 2 - Il conduttore può recedere. Il preavviso è di sei mesi.\nNuova riga"
    assert _sentences(text) == [
        "Art. 2 - Il conduttore può recedere.",
        "Il preavviso è di sei mesi.",
        "Nuova riga",
    ]


class FailingMessages:
    def __init__(self, exc):
        self.exc = exc

    async def create(self, **kwargs):
        raise self.exc


async def test_claude_provider_maps_connection_errors():
    import anthropic
    import httpx2

    provider = ClaudeProvider(model="claude-opus-5-5", api_key="test-key")
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    provider.client = SimpleNamespace(
        beta=SimpleNamespace(messages=FailingMessages(anthropic.APIConnectionError(request=request)))
    )
    with pytest.raises(LLMError) as exc:
        await provider.complete("system", [{"role": "user", "content": "x"}])
    assert exc.value.status_code == 503
