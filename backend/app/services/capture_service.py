import hashlib
import uuid
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.core.logging import get_logger
from app.models.memory import Capture
from app.repositories.capture_repository import CaptureRepository
from app.schemas.capture import (
    CaptureCreateRequest,
    CaptureListResponse,
    CaptureResponse,
)

logger = get_logger(__name__)

EnqueueCaptureFn = Callable[[uuid.UUID, uuid.UUID], Awaitable[None]]


class CaptureService:
    """Domain service for capture ingestion, listing, and retry orchestration."""

    def __init__(
        self,
        *,
        session: AsyncSession,
        capture_repository: CaptureRepository,
        enqueue_capture: EnqueueCaptureFn,
    ) -> None:
        self._session = session
        self._repo = capture_repository
        self._enqueue_capture = enqueue_capture

    @staticmethod
    def _compute_hash(content: str) -> str:
        return hashlib.sha256(content.encode("utf-8")).hexdigest()

    async def create_capture(
        self, *, user_id: uuid.UUID, payload: CaptureCreateRequest
    ) -> tuple[CaptureResponse, bool]:
        """Persist a capture idempotently and enqueue background processing.

        Returns ``(capture_response, created_new)``.
        """
        if payload.idempotency_key:
            existing = await self._repo.get_by_idempotency_key(
                user_id=user_id, idempotency_key=payload.idempotency_key
            )
            if existing is not None:
                return CaptureResponse.model_validate(existing), False

        if payload.device_id is not None:
            from sqlalchemy import select
            from app.models.user import Device

            dev_res = await self._session.execute(
                select(Device).where(
                    Device.id == payload.device_id,
                    Device.user_id == user_id,
                )
            )
            if dev_res.scalar_one_or_none() is None:
                raise NotFoundError("Device not found for user.")

        capture = await self._repo.create(
            user_id=user_id,
            device_id=payload.device_id,
            source_type=payload.source_type,
            raw_content=payload.raw_content,
            content_hash=self._compute_hash(payload.raw_content),
            idempotency_key=payload.idempotency_key,
            metadata_json=payload.metadata_json,
        )
        # Commit BEFORE enqueuing so the worker is guaranteed to see the row
        # and the capture is never silently lost even if Redis is briefly unavailable.
        await self._session.commit()
        await self._session.refresh(capture)

        try:
            await self._enqueue_capture(capture.id, user_id)
        except Exception as exc:
            logger.error(
                "Failed to enqueue capture job; capture remains safely persisted",
                extra={
                    "extra_fields": {
                        "capture_id": str(capture.id),
                        "error_type": type(exc).__name__,
                    }
                },
            )

        return CaptureResponse.model_validate(capture), True

    async def list_captures(
        self,
        *,
        user_id: uuid.UUID,
        status: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> CaptureListResponse:
        items, total = await self._repo.list_paginated(
            user_id=user_id, status=status, limit=limit, offset=offset
        )
        return CaptureListResponse(
            items=[CaptureResponse.model_validate(item) for item in items],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def get_capture(
        self, *, user_id: uuid.UUID, capture_id: uuid.UUID
    ) -> CaptureResponse:
        capture = await self._repo.get_for_user(
            user_id=user_id, record_id=capture_id
        )
        if capture is None:
            raise NotFoundError("Capture not found.")
        return CaptureResponse.model_validate(capture)

    async def retry_capture(
        self, *, user_id: uuid.UUID, capture_id: uuid.UUID
    ) -> CaptureResponse:
        capture: Capture | None = await self._repo.get_for_user(
            user_id=user_id, record_id=capture_id
        )
        if capture is None:
            raise NotFoundError("Capture not found.")
        if capture.status == "processed":
            raise ConflictError("Capture has already been processed.")

        await self._repo.reset_for_retry(capture)
        await self._session.commit()
        await self._session.refresh(capture)

        await self._enqueue_capture(capture.id, user_id)
        return CaptureResponse.model_validate(capture)
