import logging
import os
from functools import lru_cache

from src.config import settings
from src.services.llm.base import LLMProvider

logger = logging.getLogger(__name__)


@lru_cache
def get_llm() -> LLMProvider:
    provider = settings.LLM_PROVIDER
    if provider == "auto":
        provider = "anthropic" if (settings.ANTHROPIC_API_KEY or os.getenv("ANTHROPIC_API_KEY")) else "mock"

    if provider == "anthropic":
        from src.services.llm.claude import ClaudeProvider

        logger.info("LLM provider: Claude (%s)", settings.LLM_MODEL)
        return ClaudeProvider(
            model=settings.LLM_MODEL,
            max_tokens=settings.LLM_MAX_TOKENS,
            effort=settings.LLM_EFFORT,
            refusal_fallback=settings.LLM_REFUSAL_FALLBACK,
            api_key=settings.ANTHROPIC_API_KEY,
            image_model=settings.IMAGE_DESCRIPTION_MODEL,
            image_effort=settings.IMAGE_DESCRIPTION_EFFORT,
        )

    if provider == "claude-cli":
        from src.services.llm.claude_cli import ClaudeCLIProvider

        logger.info("LLM provider: CLI di Claude Code (%s)", settings.LLM_MODEL)
        return ClaudeCLIProvider(
            model=settings.LLM_MODEL,
            effort=settings.LLM_EFFORT,
            image_model=settings.IMAGE_DESCRIPTION_MODEL,
            image_effort=settings.IMAGE_DESCRIPTION_EFFORT,
            command=settings.CLAUDE_CLI_COMMAND,
        )

    from src.services.llm.mock import MockProvider

    logger.warning("LLM provider: mock (nessuna API key configurata)")
    return MockProvider()
