import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agent.base import AIProvider, EmbeddingProvider
from app.core.errors import NotFoundError
from app.core.logging import get_logger
from app.models.memory import Capture
from app.repositories.capture_repository import CaptureRepository
from app.repositories.memory_repository import MemoryRepository
from app.services.memory_service import MemoryEngineService

logger = get_logger(__name__)


def extract_usable_text(capture: Capture) -> str:
    """Extract usable text from a capture based on its source_type."""
    raw = capture.raw_content.strip()
    if capture.source_type == "link":
        title = capture.metadata_json.get("title")
        notes = capture.metadata_json.get("notes")
        parts = [p for p in (title, raw, notes) if isinstance(p, str) and p.strip()]
        return "\n".join(parts)
    if capture.source_type == "image_metadata":
        caption = capture.metadata_json.get("caption")
        alt_text = capture.metadata_json.get("alt_text")
        parts = [p for p in (caption, alt_text, raw) if isinstance(p, str) and p.strip()]
        return "\n".join(parts)
    return raw


class CaptureProcessingPipeline:
    """Idempotent, retryable 14-step pipeline: Capture -> Memory + Provenance + Embeddings."""

    def __init__(
        self,
        *,
        session_factory: async_sessionmaker[AsyncSession],
        ai_provider: AIProvider,
        embedding_provider: EmbeddingProvider,
    ) -> None:
        self._session_factory = session_factory
        self._ai_provider = ai_provider
        self._embedding_provider = embedding_provider

    async def process_capture(
        self, *, capture_id: uuid.UUID, user_id: uuid.UUID
    ) -> Capture:
        # Step 1-3: Load capture with row lock, verify ownership, check idempotency
        async with self._session_factory() as session:
            capture_repo = CaptureRepository(session)
            capture = await capture_repo.get_for_user_for_update(
                user_id=user_id, record_id=capture_id
            )
            if capture is None:
                raise NotFoundError("Capture not found for user.")

            if capture.status in ("processed", "processing"):
                logger.info(
                    "Capture already %s; skipping idempotently",
                    capture.status,
                    extra={"extra_fields": {"capture_id": str(capture_id)}},
                )
                return capture

            await capture_repo.mark_processing(capture)
            await session.commit()

        # Steps 4-14 inside an atomic transaction
        try:
            async with self._session_factory() as session:
                capture_repo = CaptureRepository(session)
                memory_repo = MemoryRepository(session)
                memory_engine = MemoryEngineService(
                    memory_repository=memory_repo,
                    embedding_provider=self._embedding_provider,
                )

                capture = await capture_repo.get_for_user(
                    user_id=user_id, record_id=capture_id
                )
                if capture is None:
                    raise NotFoundError("Capture disappeared during processing.")

                # Step 4: Extract usable text
                usable_text = extract_usable_text(capture)
                if not usable_text:
                    raise ValueError("Capture contains no extractable text.")

                # Steps 5-7: Classify, extract entities/concepts, detect candidates
                extraction = await self._ai_provider.extract_capture(
                    text=usable_text,
                    source_type=capture.source_type,
                )

                extraction_meta: dict[str, object] = {
                    "classification": extraction.classification,
                    "provider": extraction.provider,
                    "model": extraction.model,
                    "is_mock": extraction.is_mock,
                    "possible_ideas": extraction.possible_ideas,
                    "possible_projects": extraction.possible_projects,
                    "possible_tasks": extraction.possible_tasks,
                    "possible_commitments": extraction.possible_commitments,
                }

                # Steps 8-13: Search existing, deduplicate, create/update memories,
                # create MemorySource, generate embeddings, create relationships
                for candidate in extraction.memories:
                    await memory_engine.ingest_candidate(
                        user_id=user_id,
                        capture=capture,
                        candidate=candidate,
                        extraction_metadata=extraction_meta,
                    )

                # Step 14: Mark capture processed ONLY after memory operations succeed
                await capture_repo.mark_processed(
                    capture, processed_at=datetime.now(UTC)
                )
                await session.commit()
                await session.refresh(capture)
                return capture

        except Exception as exc:
            logger.error(
                "Capture processing failed",
                extra={
                    "extra_fields": {
                        "capture_id": str(capture_id),
                        "error_type": type(exc).__name__,
                    }
                },
            )
            async with self._session_factory() as err_session:
                err_repo = CaptureRepository(err_session)
                failed_capture = await err_repo.get_for_user(
                    user_id=user_id, record_id=capture_id
                )
                if failed_capture is not None:
                    safe_detail = (
                        exc.message
                        if hasattr(exc, "message") and isinstance(getattr(exc, "message"), str)
                        else "Capture processing failed."
                    )
                    await err_repo.mark_failed(
                        failed_capture,
                        error_message=f"{type(exc).__name__}: {safe_detail}",
                    )
                    await err_session.commit()
            raise
