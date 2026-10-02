"""Provider che usa la CLI di Claude Code (`claude -p`) al posto delle API.

Le richieste usano l'account con cui è stato fatto il login in Claude Code, quindi
l'app si prova con il modello vero anche senza ANTHROPIC_API_KEY. È pensato per lo
sviluppo in locale da parte di chi ha fatto il login, non per servire altri utenti."""

import asyncio
import base64
import json
import logging
import os
import shlex
import tempfile
from collections.abc import AsyncIterator
from contextlib import aclosing

from src.services.llm.base import ChatMessage, LLMError

logger = logging.getLogger(__name__)

TRUNCATED_NOTE = "\n\n_[Risposta troncata]_"

# Variabili da non passare alla CLI: con ANTHROPIC_API_KEY userebbe la chiave invece
# del login, CLAUDECODE la fa sentire dentro un'altra sessione di Claude Code
_HIDDEN_ENV = ("ANTHROPIC_API_KEY", "CLAUDECODE")
_ROLE_NAMES = {"user": "Utente", "assistant": "Assistente"}


def _with_history(messages: list[ChatMessage]) -> str:
    """La CLI riceve un solo messaggio: la conversazione precedente va nel testo"""
    *history, last = messages
    if not history:
        return last["content"]
    turns = "\n\n".join(f"{_ROLE_NAMES[m['role']]}: {m['content']}" for m in history)
    return f"<conversazione_precedente>\n{turns}\n</conversazione_precedente>\n\n{last['content']}"


class ClaudeCLIProvider:
    name = "claude-cli"
    offline = False

    def __init__(
        self,
        model: str,
        effort: str | None = "medium",
        image_model: str | None = None,
        image_effort: str | None = "low",
        command: str = "claude",
        timeout: float = 300,
    ):
        self.model = model
        self.effort = effort
        self.image_model = image_model or model
        self.image_effort = image_effort
        self.command = shlex.split(command)
        self.timeout = timeout
        # Cartella vuota: la CLI non deve leggere CLAUDE.md o memoria di un progetto
        self.workdir = tempfile.mkdtemp(prefix="claude-cli-")

    def _args(self, system: str, model: str, effort: str | None, partial: bool) -> list[str]:
        args = [
            *self.command,
            "-p",
            "--input-format", "stream-json",
            "--output-format", "stream-json",
            "--verbose",
            "--system-prompt", system,
            "--model", model,
            # solo il modello: niente strumenti, server MCP, comandi o sessioni salvate
            "--tools", "",
            "--strict-mcp-config",
            "--disable-slash-commands",
            "--no-session-persistence",
            "--setting-sources", "",
        ]
        if effort:
            args += ["--effort", effort]
        if partial:
            args.append("--include-partial-messages")
        return args

    async def _run(
        self, system: str, content: list[dict], model: str, effort: str | None, partial: bool
    ) -> AsyncIterator[dict]:
        """Avvia la CLI con un messaggio utente e restituisce gli eventi JSON in uscita"""
        env = {k: v for k, v in os.environ.items() if k not in _HIDDEN_ENV}
        try:
            process = await asyncio.create_subprocess_exec(
                *self._args(system, model, effort, partial),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=self.workdir,
                env=env,
                limit=32 * 1024 * 1024,  # una riga contiene la risposta intera
            )
        except FileNotFoundError as e:
            raise LLMError(
                f"Comando '{self.command[0]}' non trovato: installa Claude Code o usa un altro LLM_PROVIDER.",
                503,
            ) from e

        # letto in parallelo: se nessuno lo svuota, la CLI può bloccarsi scrivendoci
        stderr = asyncio.create_task(process.stderr.read())
        try:
            message = {"type": "user", "message": {"role": "user", "content": content}}
            process.stdin.write(json.dumps(message).encode() + b"\n")
            await process.stdin.drain()
            process.stdin.close()

            while True:
                try:
                    line = await asyncio.wait_for(process.stdout.readline(), self.timeout)
                except asyncio.TimeoutError as e:
                    raise LLMError("Claude non ha risposto in tempo.", 504) from e
                if not line:
                    break
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    continue

            await process.wait()
            if process.returncode:
                output = (await stderr).decode(errors="replace").strip()
                logger.error("La CLI di Claude è terminata con codice %s: %s", process.returncode, output[-500:])
                raise LLMError("La CLI di Claude non è riuscita a rispondere.", 503)
        finally:
            # risposta interrotta (client disconnesso, errore): ferma la CLI
            if process.returncode is None:
                process.kill()
                await process.wait()
            stderr.cancel()

    @staticmethod
    def _check_result(event: dict) -> None:
        if event.get("is_error") or event.get("subtype") != "success":
            detail = event.get("result") or ", ".join(event.get("errors") or []) or event.get("subtype")
            logger.error("Errore dalla CLI di Claude: %s", detail)
            raise LLMError(f"Claude non ha risposto: {detail}", 503)
        if event.get("stop_reason") == "refusal":
            raise LLMError("Il modello ha rifiutato di rispondere a questa richiesta.", 422)

    async def stream(
        self,
        system: str,
        messages: list[ChatMessage],
        model: str | None = None,
        effort: str | None = None,
    ) -> AsyncIterator[str]:
        content = [{"type": "text", "text": _with_history(messages)}]
        result = None
        run = self._run(system, content, model or self.model, effort or self.effort, partial=True)
        async with aclosing(run) as events:
            async for event in events:
                if event.get("type") == "stream_event":
                    inner = event.get("event", {})
                    delta = inner.get("delta", {})
                    if inner.get("type") == "content_block_delta" and delta.get("type") == "text_delta":
                        yield delta["text"]
                elif event.get("type") == "result":
                    result = event

        if result is None:
            raise LLMError("La CLI di Claude non ha restituito una risposta.", 503)
        self._check_result(result)
        if result.get("stop_reason") == "max_tokens":
            yield TRUNCATED_NOTE

    async def describe_image(self, image: bytes, media_type: str, prompt: str) -> str:
        content = [
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": media_type,
                    "data": base64.standard_b64encode(image).decode("ascii"),
                },
            },
            {"type": "text", "text": prompt},
        ]
        system = "Descrivi le immagini estratte dai documenti seguendo le istruzioni."
        result = None
        async with aclosing(
            self._run(system, content, self.image_model, self.image_effort, partial=False)
        ) as events:
            async for event in events:
                if event.get("type") == "result":
                    result = event

        if result is None:
            raise LLMError("La CLI di Claude non ha restituito una risposta.", 503)
        try:
            self._check_result(result)
        except LLMError as e:
            if e.status_code == 422:  # rifiuto: nessuna descrizione
                return ""
            raise
        return (result.get("result") or "").strip()
