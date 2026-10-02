import base64
import logging
from collections.abc import AsyncIterator

import anthropic
from anthropic import AsyncAnthropic

from src.services.llm.base import ChatMessage, LLMError

logger = logging.getLogger(__name__)

TRUNCATED_NOTE = "\n\n_[Risposta troncata]_"


def _to_llm_error(e: anthropic.AnthropicError) -> LLMError:
    if isinstance(e, anthropic.AuthenticationError):
        logger.error("Autenticazione Anthropic fallita: %s", e)
        return LLMError("Servizio AI non configurato correttamente (API key non valida).", 503)
    if isinstance(e, anthropic.RateLimitError):
        return LLMError("Troppe richieste al servizio AI, riprova tra poco.", 429)
    if isinstance(e, anthropic.BadRequestError):
        logger.error("Richiesta rifiutata dall'API: %s", e.message)
        return LLMError("Richiesta non valida per il servizio AI.", 502)
    if isinstance(e, anthropic.APIStatusError):
        logger.error("Errore API Anthropic %s: %s", e.status_code, e.message)
        return LLMError("Il servizio AI non è al momento disponibile.", 503)
    logger.error("Connessione ad Anthropic fallita: %s", e)
    return LLMError("Impossibile contattare il servizio AI.", 503)


class ClaudeProvider:
    """Provider basato sulle API di Anthropic (Claude)"""

    name = "anthropic"
    offline = False

    def __init__(
        self,
        model: str,
        max_tokens: int = 16000,
        effort: str = "medium",
        refusal_fallback: bool = True,
        api_key: str | None = None,
        image_model: str | None = None,
        image_effort: str | None = "low",
    ):
        # Senza api_key esplicita l'SDK risolve le credenziali dall'ambiente
        self.client = AsyncAnthropic(api_key=api_key) if api_key else AsyncAnthropic()
        self.model = model
        self.max_tokens = max_tokens
        self.effort = effort
        self.refusal_fallback = refusal_fallback
        self.image_model = image_model or model
        self.image_effort = image_effort

    async def stream(
        self,
        system: str,
        messages: list[ChatMessage],
        model: str | None = None,
        effort: str | None = None,
    ) -> AsyncIterator[str]:
        kwargs = {}
        if self.refusal_fallback:
            # Se il modello declina per policy, l'API riprova su un modello di fallback,
            # che continua la risposta nello stesso stream
            kwargs["betas"] = ["server-side-fallback-2026-07-01"]
            kwargs["fallbacks"] = "default"

        try:
            async with self.client.beta.messages.stream(
                model=model or self.model,
                max_tokens=self.max_tokens,
                # Il system prompt è stabile: lo mettiamo in cache tra le richieste
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=messages,
                output_config={"effort": effort or self.effort},
                **kwargs,
            ) as stream:
                async for text in stream.text_stream:
                    yield text
                message = await stream.get_final_message()
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as e:
            raise _to_llm_error(e) from e

        if message.stop_reason == "refusal":
            raise LLMError("Il modello ha rifiutato di rispondere a questa richiesta.", 422)
        if message.stop_reason == "max_tokens":
            logger.warning("Risposta troncata (max_tokens=%s)", self.max_tokens)
            yield TRUNCATED_NOTE

    async def describe_image(self, image: bytes, media_type: str, prompt: str) -> str:
        kwargs = {}
        if self.image_effort:
            kwargs["output_config"] = {"effort": self.image_effort}
        try:
            response = await self.client.messages.create(
                model=self.image_model,
                max_tokens=1024,
                messages=[{
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": media_type,
                                "data": base64.standard_b64encode(image).decode("ascii"),
                            },
                        },
                        {"type": "text", "text": prompt},
                    ],
                }],
                **kwargs,
            )
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as e:
            raise _to_llm_error(e) from e

        if response.stop_reason == "refusal":
            return ""
        return "".join(block.text for block in response.content if block.type == "text").strip()
