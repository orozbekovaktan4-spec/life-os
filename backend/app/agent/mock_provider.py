import hashlib
import math
import re

from app.agent.base import (
    CaptureExtractionResult,
    ChatCompletionRequest,
    ChatCompletionResponse,
    ExtractedMemoryCandidate,
)

_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "that",
        "with",
        "this",
        "from",
        "have",
        "will",
        "about",
        "into",
        "your",
        "are",
        "was",
        "were",
        "been",
        "they",
        "their",
        "them",
        "what",
        "when",
        "where",
        "which",
        "while",
        "would",
        "could",
        "should",
        "need",
        "want",
    }
)


class DeterministicMockAIProvider:
    """Deterministic mock AI provider for local development and automated testing.

    Explicitly marks all outputs with ``provider='mock'`` and ``is_mock=True``.
    Never claims to be real cloud AI processing.
    """

    model_id = "deterministic-mock-v1"

    async def complete_chat(
        self, request: ChatCompletionRequest
    ) -> ChatCompletionResponse:
        last_user = next(
            (m["content"] for m in reversed(request.messages) if m.get("role") == "user"),
            "",
        )
        first_source = re.search(
            r"(?m)^\[1\] ([^\n]+)", request.system_prompt or ""
        )
        content = (
            f"[mock-ai] Based on saved memory [1]: {first_source.group(1)[:500]}"
            if first_source
            else f"[mock-ai] Received: {last_user[:120]}"
        )
        return ChatCompletionResponse(
            content=content,
            model=self.model_id,
            provider="mock",
        )

    async def extract_capture(
        self, *, text: str, source_type: str
    ) -> CaptureExtractionResult:
        cleaned = " ".join(text.strip().split())
        lower = cleaned.lower()

        is_ambiguous = any(
            kw in lower
            for kw in ("maybe", "perhaps", "might", "not sure", "possibly", "?")
        )
        if any(kw in lower for kw in ("idea:", "what if", "brainstorm")):
            classification = "idea"
        elif any(kw in lower for kw in ("project", "roadmap", "milestone")):
            classification = "project"
        elif any(kw in lower for kw in ("todo:", "task:", "remind me", "need to")):
            classification = "task_candidate"
        elif source_type == "link" or "http://" in lower or "https://" in lower:
            classification = "reference"
        else:
            classification = "note"

        # Extract capitalized multi/single words as entities (deterministic heuristic)
        raw_entities = re.findall(r"\b[A-Z][a-zA-Z0-9_-]{2,}\b", cleaned)
        entities = list(dict.fromkeys(raw_entities))[:8]

        # Extract significant lowercase keywords as concepts
        words = re.findall(r"\b[a-z]{4,}\b", lower)
        concepts = list(
            dict.fromkeys(w for w in words if w not in _STOPWORDS)
        )[:8]

        possible_ideas = [cleaned] if classification == "idea" else []
        possible_projects = [cleaned] if classification == "project" else []
        possible_tasks = [cleaned] if classification == "task_candidate" else []
        possible_commitments = (
            [cleaned]
            if any(
                kw in lower
                for kw in ("i will", "promised", "commit", "by friday", "by monday", "deadline")
            )
            else []
        )

        first_sentence = re.split(r"[.!?\n]+", cleaned, maxsplit=1)[0].strip()
        title = (first_sentence[:96] + "…") if len(first_sentence) > 96 else first_sentence
        if not title:
            title = f"Captured {source_type}"

        confidence = 0.45 if is_ambiguous else 0.82

        candidate = ExtractedMemoryCandidate(
            title=title,
            content=cleaned,
            memory_type=classification,  # type: ignore[arg-type]
            confidence=confidence,
            entities=entities,
            concepts=concepts,
            source_excerpt=cleaned[:240],
        )

        return CaptureExtractionResult(
            classification=classification,
            entities=entities,
            concepts=concepts,
            possible_ideas=possible_ideas,
            possible_projects=possible_projects,
            possible_tasks=possible_tasks,
            possible_commitments=possible_commitments,
            memories=[candidate],
            provider="mock",
            model=self.model_id,
            is_mock=True,
        )


class DeterministicMockEmbeddingProvider:
    """Deterministic bag-of-tokens hash embedding generator for local/test use.

    Produces unit-normalized vectors so cosine similarity reflects token overlap.
    """

    def __init__(
        self,
        *,
        model_name: str = "mock-embedding-v1",
        dimension: int = 1536,
    ) -> None:
        self._model_name = model_name
        self._dimension = dimension

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def dimension(self) -> int:
        return self._dimension

    async def embed_text(self, text: str) -> list[float]:
        vector = [0.0] * self._dimension
        tokens = re.findall(r"[a-z0-9]+", text.lower())
        if not tokens:
            vector[0] = 1.0
            return vector

        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % self._dimension
            sign = 1.0 if (digest[4] % 2 == 0) else -1.0
            vector[idx] += sign

        norm = math.sqrt(sum(v * v for v in vector))
        if norm == 0.0:
            vector[0] = 1.0
            return vector
        return [v / norm for v in vector]
