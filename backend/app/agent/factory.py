from app.agent.base import AIProvider, EmbeddingProvider
from app.agent.mock_provider import (
    DeterministicMockAIProvider,
    DeterministicMockEmbeddingProvider,
)
from app.agent.openai_provider import OpenAIProvider
from app.core.config import Settings
from app.core.logging import get_logger

logger = get_logger(__name__)


def build_ai_provider(settings: Settings) -> AIProvider:
    """Select and construct the configured AI provider."""
    if settings.ai_provider == "openai":
        if settings.openai_api_key:
            return OpenAIProvider(
                api_key=settings.openai_api_key,
                base_url=settings.openai_base_url,
                chat_model=settings.openai_chat_model,
                embedding_model=settings.embedding_model_name,
                embedding_dimension=settings.embedding_dimension,
                timeout_seconds=settings.ai_timeout_seconds,
                max_retries=settings.ai_max_retries,
                retry_base_delay_seconds=settings.ai_retry_base_delay_seconds,
            )
        if settings.environment == "production":
            raise RuntimeError(
                "OPENAI_API_KEY is required when AI_PROVIDER=openai in production."
            )
        logger.warning(
            "OPENAI_API_KEY not set in non-production environment; falling back to DeterministicMockAIProvider."
        )

    return DeterministicMockAIProvider()


def build_embedding_provider(settings: Settings) -> EmbeddingProvider:
    """Select and construct the configured Embedding provider."""
    if settings.ai_provider == "openai":
        if settings.openai_api_key:
            return OpenAIProvider(
                api_key=settings.openai_api_key,
                base_url=settings.openai_base_url,
                chat_model=settings.openai_chat_model,
                embedding_model=settings.embedding_model_name,
                embedding_dimension=settings.embedding_dimension,
                timeout_seconds=settings.ai_timeout_seconds,
                max_retries=settings.ai_max_retries,
                retry_base_delay_seconds=settings.ai_retry_base_delay_seconds,
            )
        if settings.environment == "production":
            raise RuntimeError(
                "OPENAI_API_KEY is required when AI_PROVIDER=openai in production."
            )

    return DeterministicMockEmbeddingProvider(
        model_name=f"mock-{settings.embedding_model_name}",
        dimension=settings.embedding_dimension,
    )
