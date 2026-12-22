import json

import httpx
import pytest

from app.agent.mock_provider import (
    DeterministicMockAIProvider,
    DeterministicMockEmbeddingProvider,
)
from app.agent.openai_provider import OpenAIProvider
from app.core.errors import ExternalServiceError


async def test_mock_ai_provider_marks_output_as_mock() -> None:
    provider = DeterministicMockAIProvider()
    result = await provider.extract_capture(
        text="Idea: Build a local-first memory timeline for LIFE OS.",
        source_type="text",
    )
    assert result.provider == "mock"
    assert result.is_mock is True
    assert result.classification == "idea"
    assert len(result.memories) == 1


async def test_mock_embedding_provider_respects_dimension() -> None:
    provider = DeterministicMockEmbeddingProvider(dimension=768)
    vec = await provider.embed_text("local first personal AI")
    assert len(vec) == 768
    assert provider.dimension == 768


async def test_openai_provider_validates_structured_extraction() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/chat/completions")
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "classification": "note",
                                    "entities": ["LIFE OS"],
                                    "concepts": ["architecture"],
                                    "possible_ideas": [],
                                    "possible_projects": [],
                                    "possible_tasks": [],
                                    "possible_commitments": [],
                                    "memories": [
                                        {
                                            "title": "Architecture decision",
                                            "content": "Use PostgreSQL with pgvector.",
                                            "memory_type": "note",
                                            "confidence": 0.91,
                                            "entities": ["PostgreSQL"],
                                            "concepts": ["pgvector"],
                                            "source_excerpt": "Use PostgreSQL with pgvector",
                                        }
                                    ],
                                }
                            )
                        }
                    }
                ]
            },
        )

    provider = OpenAIProvider(
        api_key="test-key",
        max_retries=0,
        transport=httpx.MockTransport(handler),
    )
    result = await provider.extract_capture(
        text="Use PostgreSQL with pgvector.", source_type="text"
    )
    assert result.provider == "openai"
    assert result.is_mock is False
    assert result.memories[0].title == "Architecture decision"


async def test_openai_provider_rejects_malformed_json() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "not-valid-json"}}]},
        )

    provider = OpenAIProvider(
        api_key="test-key",
        max_retries=0,
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ExternalServiceError, match="malformed"):
        await provider.extract_capture(text="hello", source_type="text")


async def test_openai_provider_retries_on_429_rate_limit() -> None:
    attempts = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(429, headers={"Retry-After": "0.01"})
        return httpx.Response(
            200,
            json={"data": [{"embedding": [0.1, 0.2, 0.3, 0.4]}]},
        )

    provider = OpenAIProvider(
        api_key="test-key",
        embedding_dimension=4,
        max_retries=2,
        retry_base_delay_seconds=0.1,
        transport=httpx.MockTransport(handler),
    )
    vec = await provider.embed_text("hello")
    assert attempts == 2
    assert vec == [0.1, 0.2, 0.3, 0.4]


async def test_openai_provider_raises_after_timeout_retries() -> None:
    attempts = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        raise httpx.ReadTimeout("timed out")

    provider = OpenAIProvider(
        api_key="test-key",
        max_retries=1,
        retry_base_delay_seconds=0.1,
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(ExternalServiceError, match="timed out"):
        await provider.embed_text("hello")
    assert attempts == 2
