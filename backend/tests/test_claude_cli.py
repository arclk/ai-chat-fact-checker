import base64
import json
import shlex
import sys

import pytest

from src.services.llm import LLMError
from src.services.llm.claude_cli import TRUNCATED_NOTE, ClaudeCLIProvider

# Finto comando `claude`: registra argomenti, stdin e ambiente e risponde
# con eventi stream-json secondo FAKE_CLAUDE_MODE
FAKE_CLAUDE = r'''
import json, os, sys

message = json.loads(sys.stdin.readline())
with open(os.environ["FAKE_CLAUDE_LOG"], "w") as f:
    json.dump({
        "argv": sys.argv[1:],
        "message": message,
        "cwd": os.getcwd(),
        "env": {k: k in os.environ for k in ("ANTHROPIC_API_KEY", "CLAUDECODE")},
    }, f)

mode = os.environ.get("FAKE_CLAUDE_MODE", "ok")
if mode == "crash":
    sys.stderr.write("errore inatteso\n")
    sys.exit(1)

def emit(event):
    print(json.dumps(event), flush=True)

emit({"type": "system", "subtype": "init", "model": "claude-opus-5-5"})
for text in ("Ciao ", "mondo"):
    emit({"type": "stream_event", "event": {
        "type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}}})
result = {"type": "result", "subtype": "success", "is_error": False, "result": "Ciao mondo", "stop_reason": "end_turn"}
if mode == "error":
    result.update(is_error=True, result="Not logged in · Please run /login")
elif mode in ("refusal", "max_tokens"):
    result["stop_reason"] = mode
emit(result)
'''


@pytest.fixture
def fake_cli(tmp_path, monkeypatch):
    script = tmp_path / "fake_claude.py"
    script.write_text(FAKE_CLAUDE)
    log = tmp_path / "log.json"
    monkeypatch.setenv("FAKE_CLAUDE_LOG", str(log))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "chiave-da-non-passare")
    monkeypatch.setenv("CLAUDECODE", "1")

    def make(mode="ok", **kwargs):
        monkeypatch.setenv("FAKE_CLAUDE_MODE", mode)
        command = f"{shlex.quote(sys.executable)} {shlex.quote(str(script))}"
        provider = ClaudeCLIProvider(model="claude-opus-5-5", command=command, **kwargs)
        return provider, lambda: json.loads(log.read_text())

    return make


async def collect(provider, messages):
    return [text async for text in provider.stream("Sistema", messages)]


async def test_cli_streams_text_with_the_conversation(fake_cli):
    provider, log = fake_cli()
    messages = [
        {"role": "user", "content": "Prima domanda"},
        {"role": "assistant", "content": "Prima risposta"},
        {"role": "user", "content": "Seconda domanda"},
    ]
    assert await collect(provider, messages) == ["Ciao ", "mondo"]

    call = log()
    argv = call["argv"]
    assert argv[argv.index("--system-prompt") + 1] == "Sistema"
    assert argv[argv.index("--model") + 1] == "claude-opus-5-5"
    assert argv[argv.index("--effort") + 1] == "medium"
    assert argv[argv.index("--tools") + 1] == ""
    assert "--include-partial-messages" in argv and "--no-session-persistence" in argv
    assert call["message"]["message"]["content"] == [{"type": "text", "text": (
        "<conversazione_precedente>\nUtente: Prima domanda\n\nAssistente: Prima risposta\n"
        "</conversazione_precedente>\n\nSeconda domanda"
    )}]
    # usa il login, non la chiave, e non legge i file di un progetto
    assert call["env"] == {"ANTHROPIC_API_KEY": False, "CLAUDECODE": False}
    assert call["cwd"].endswith(provider.workdir.rsplit("/", 1)[-1])


async def test_cli_single_question_is_sent_as_is(fake_cli):
    provider, log = fake_cli()
    await collect(provider, [{"role": "user", "content": "Domanda"}])
    assert log()["message"]["message"]["content"][0]["text"] == "Domanda"


@pytest.mark.parametrize("mode, status", [("error", 503), ("refusal", 422), ("crash", 503)])
async def test_cli_failures_become_llm_errors(fake_cli, mode, status):
    provider, _ = fake_cli(mode)
    with pytest.raises(LLMError) as exc:
        await collect(provider, [{"role": "user", "content": "x"}])
    assert exc.value.status_code == status


async def test_cli_marks_truncated_answers(fake_cli):
    provider, _ = fake_cli("max_tokens")
    assert (await collect(provider, [{"role": "user", "content": "x"}]))[-1] == TRUNCATED_NOTE


async def test_cli_describes_images(fake_cli):
    provider, log = fake_cli(image_model="claude-haiku-5-5")
    text = await provider.describe_image(b"\x89PNG...", "image/png", "Descrivi l'immagine")
    assert text == "Ciao mondo"

    call = log()
    argv = call["argv"]
    assert argv[argv.index("--model") + 1] == "claude-haiku-5-5"
    assert argv[argv.index("--effort") + 1] == "low"
    assert "--include-partial-messages" not in argv
    image, prompt = call["message"]["message"]["content"]
    assert image["source"]["data"] == base64.standard_b64encode(b"\x89PNG...").decode()
    assert prompt == {"type": "text", "text": "Descrivi l'immagine"}


async def test_cli_refused_image_has_no_description(fake_cli):
    provider, _ = fake_cli("refusal")
    assert await provider.describe_image(b"x", "image/png", "Descrivi") == ""


async def test_missing_cli_command():
    provider = ClaudeCLIProvider(model="claude-opus-5-5", command="comando-che-non-esiste-xyz")
    with pytest.raises(LLMError) as exc:
        await collect(provider, [{"role": "user", "content": "x"}])
    assert exc.value.status_code == 503


def test_factory_selects_the_cli_provider(monkeypatch):
    from src.config import settings
    from src.services.llm import get_llm

    monkeypatch.setattr(settings, "LLM_PROVIDER", "claude-cli")
    get_llm.cache_clear()
    assert isinstance(get_llm(), ClaudeCLIProvider)
