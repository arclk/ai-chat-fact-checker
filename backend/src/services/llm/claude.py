import logging

from anthropic import AsyncAnthropic

from src.services.llm.base import ChatMessage, LLMError

logger = logging.getLogger(__name__)


class ClaudeProvider:
    """Provider basato sulle API di Anthropic (Claude)"""

    name = "anthropic"

    def __init__(
        self,
        model: str,
        max_tokens: int = 16000,
        effort: str = "medium",
        refusal_fallback: bool = True,
        api_key: str | None = None,
    ):
        # Senza api_key esplicita l'SDK risolve le credenziali dall'ambiente
        self.client = AsyncAnthropic(api_key=api_key) if api_key else AsyncAnthropic()
        self.model = model
        self.max_tokens = max_tokens
        self.effort = effort
        self.refusal_fallback = refusal_fallback

    async def complete(self, system: str, messages: list[ChatMessage]) -> str:
        kwargs = {}
        if self.refusal_fallback:
            # Se il modello declina per policy, l'API riprova su un modello di fallback
            kwargs["betas"] = ["server-side-fallback-2026-07-01"]
            kwargs["fallbacks"] = "default"

        response = await self.client.beta.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            # Il system prompt è stabile: lo mettiamo in cache tra le richieste
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=messages,
            output_config={"effort": self.effort},
            **kwargs,
        )

        if response.stop_reason == "refusal":
            raise LLMError("Il modello ha rifiutato di rispondere a questa richiesta.", 422)

        text = "".join(block.text for block in response.content if block.type == "text").strip()
        if response.stop_reason == "max_tokens":
            logger.warning("Risposta troncata (max_tokens=%s)", self.max_tokens)
            text += "\n\n_[Risposta troncata]_"
        return text
