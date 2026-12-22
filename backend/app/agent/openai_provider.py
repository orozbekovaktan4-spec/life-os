import asyncio
import json
from typing import Any

import httpx
from pydantic import ValidationError

from app.agent.base import (
    CaptureExtractionResult,
    ChatCompletionRequest,
    ChatCompletionResponse,
)
from app.core.errors import ExternalServiceError
from app.core.logging import get_logger

logger = get_logger(__name__)

_EXTRACTION_SYSTEM_PROMPT = """You are LIFE OS's memory extraction engine.
Analyze the user's captured text and return ONLY a JSON object with this exact schema:
{
  "classification": "note|idea|project|task_candidate|reference|journal|fact",
  "entities": ["..."],
  "concepts": ["..."],
  "possible_ideas": ["..."],
  "possible_projects": ["..."],
  "possible_tasks": ["..."],
  "possible_commitments": ["..."],
  "memories": [
    {
      "title": "Short descriptive title",
      "content": "Concise factual summary grounded strictly in the user's text",
      "memory_type": "note|idea|project|task_candidate|reference|journal|fact",
      "confidence": 0.0 to 1.0,
      "entities": ["..."],
      "concepts": ["..."],
      "source_excerpt": "Short verbatim quote from user text"
    }
  ]
}
Rules:
- Never invent facts not present in the user's capture.
- Do not store uncertain, speculative, or ambiguous statements as memory_type "fact"; use "note" or "idea" with confidence <= 0.6.
- When a capture contradicts or updates earlier information, preserve temporal context and uncertainty rather than asserting a permanent fact.
- Do not convert every intention into a task; only list clear action items under possible_tasks, and list promises/deadlines under possible_commitments.
- Preserve accuracy and return at least 1 memory when the capture contains meaningful content.
"""


class OpenAIProvider:
    """Cloud AI & Embedding provider backed by OpenAI-compatible HTTP APIs."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.openai.com/v1",
        chat_model: str = "gpt-4o-mini",
        embedding_model: str = "text-embedding-3-small",
        embedding_dimension: int = 1536,
        timeout_seconds: float = 30.0,
        max_retries: int = 3,
        retry_base_delay_seconds: float = 1.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not api_key:
            raise ValueError("OpenAI API key must not be empty.")
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._chat_model = chat_model
        self._embedding_model = embedding_model
        self._embedding_dimension = embedding_dimension
        self._timeout_seconds = timeout_seconds
        self._max_retries = max_retries
        self._retry_base_delay_seconds = retry_base_delay_seconds
        self._transport = transport

    @property
    def model_name(self) -> str:
        return self._embedding_model

    @property
    def dimension(self) -> int:
        return self._embedding_dimension

    async def _post_with_retry(
        self, path: str, payload: dict[str, Any]
    ) -> dict[str, Any]:
        url = f"{self._base_url}{path}"
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        last_error: Exception | None = None

        async with httpx.AsyncClient(
            timeout=self._timeout_seconds,
            transport=self._transport,
        ) as client:
            for attempt in range(self._max_retries + 1):
                try:
                    response = await client.post(url, headers=headers, json=payload)
                    if response.status_code == 429 or response.status_code >= 500:
                        retry_after = response.headers.get("Retry-After")
                        delay = (
                            float(retry_after)
                            if retry_after and retry_after.replace(".", "", 1).isdigit()
                            else self._retry_base_delay_seconds * (2**attempt)
                        )
                        logger.warning(
                            "OpenAI API transient error status=%s attempt=%s",
                            response.status_code,
                            attempt + 1,
                        )
                        if attempt < self._max_retries:
                            await asyncio.sleep(delay)
                            continue
                        raise ExternalServiceError(
                            f"AI provider returned HTTP {response.status_code} after retries."
                        )

                    if response.status_code >= 400:
                        logger.error(
                            "OpenAI API client error status=%s", response.status_code
                        )
                        raise ExternalServiceError(
                            f"AI provider rejected request with HTTP {response.status_code}."
                        )

                    return response.json()
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last_error = exc
                    logger.warning(
                        "OpenAI API transport/timeout error type=%s attempt=%s",
                        type(exc).__name__,
                        attempt + 1,
                    )
                    if attempt < self._max_retries:
                        await asyncio.sleep(
                            self._retry_base_delay_seconds * (2**attempt)
                        )
                        continue
                    raise ExternalServiceError(
                        "AI provider request timed out or failed due to transport error."
                    ) from exc

        raise ExternalServiceError("AI provider request failed.") from last_error

    async def complete_chat(
        self, request: ChatCompletionRequest
    ) -> ChatCompletionResponse:
        messages = list(request.messages)
        if request.system_prompt:
            messages = [{"role": "system", "content": request.system_prompt}, *messages]

        data = await self._post_with_retry(
            "/chat/completions",
            {
                "model": self._chat_model,
                "messages": messages,
                "temperature": request.temperature,
            },
        )
        content = data["choices"][0]["message"]["content"]
        return ChatCompletionResponse(
            content=content,
            model=self._chat_model,
            provider="openai",
        )

    async def extract_capture(
        self, *, text: str, source_type: str
    ) -> CaptureExtractionResult:
        data = await self._post_with_retry(
            "/chat/completions",
            {
                "model": self._chat_model,
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": _EXTRACTION_SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": f"Source type: {source_type}\n\nCaptured content:\n{text}",
                    },
                ],
            },
        )
        raw_content = data["choices"][0]["message"]["content"]
        try:
            parsed = json.loads(raw_content)
            parsed["provider"] = "openai"
            parsed["model"] = self._chat_model
            parsed["is_mock"] = False
            return CaptureExtractionResult.model_validate(parsed)
        except (json.JSONDecodeError, ValidationError, KeyError) as exc:
            logger.error(
                "AI provider returned invalid structured extraction payload: %s",
                type(exc).__name__,
            )
            raise ExternalServiceError(
                "AI provider returned malformed structured extraction output."
            ) from exc

    async def embed_text(self, text: str) -> list[float]:
        data = await self._post_with_retry(
            "/embeddings",
            {
                "model": self._embedding_model,
                "input": text,
                "dimensions": self._embedding_dimension,
            },
        )
        vector = data["data"][0]["embedding"]
        if len(vector) != self._embedding_dimension:
            raise ExternalServiceError(
                f"Expected embedding dimension {self._embedding_dimension}, got {len(vector)}."
            )
        return [float(x) for x in vector]
