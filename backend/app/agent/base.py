from dataclasses import dataclass
from typing import Literal, Protocol

from pydantic import BaseModel, Field

MemoryType = Literal[
    "note",
    "idea",
    "project",
    "task_candidate",
    "reference",
    "journal",
    "fact",
]


class ExtractedMemoryCandidate(BaseModel):
    """Pydantic-validated memory candidate extracted from a capture."""

    title: str = Field(min_length=1, max_length=500)
    content: str = Field(min_length=1)
    memory_type: MemoryType = "note"
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)
    entities: list[str] = Field(default_factory=list)
    concepts: list[str] = Field(default_factory=list)
    source_excerpt: str | None = None


class CaptureExtractionResult(BaseModel):
    """Pydantic-validated structured extraction output for a capture."""

    classification: str = Field(min_length=1, max_length=64)
    entities: list[str] = Field(default_factory=list)
    concepts: list[str] = Field(default_factory=list)
    possible_ideas: list[str] = Field(default_factory=list)
    possible_projects: list[str] = Field(default_factory=list)
    possible_tasks: list[str] = Field(default_factory=list)
    possible_commitments: list[str] = Field(default_factory=list)
    memories: list[ExtractedMemoryCandidate] = Field(default_factory=list)
    provider: str = "unknown"
    model: str = "unknown"
    is_mock: bool = False


@dataclass(frozen=True, slots=True)
class ChatCompletionRequest:
    """Provider-independent chat completion input."""

    messages: list[dict[str, str]]
    system_prompt: str | None = None
    temperature: float = 0.2


@dataclass(frozen=True, slots=True)
class ChatCompletionResponse:
    """Provider-independent chat completion output."""

    content: str
    model: str
    provider: str


class AIProvider(Protocol):
    """Interface isolating AI model providers from domain services."""

    async def complete_chat(
        self, request: ChatCompletionRequest
    ) -> ChatCompletionResponse:
        """Generate a chat completion without executing external side effects."""
        ...

    async def extract_capture(
        self, *, text: str, source_type: str
    ) -> CaptureExtractionResult:
        """Classify and extract structured memory candidates from capture text."""
        ...


class EmbeddingProvider(Protocol):
    """Interface isolating embedding generation from memory storage."""

    @property
    def model_name(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    async def embed_text(self, text: str) -> list[float]:
        """Return an embedding vector of length ``self.dimension``."""
        ...
