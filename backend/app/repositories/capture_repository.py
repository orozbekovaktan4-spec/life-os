import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.memory import Capture
from app.repositories.base import UserScopedRepository


class CaptureRepository(UserScopedRepository[Capture]):
    """User-scoped data-access repository for Capture entities."""

    model = Capture

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def get_for_user_for_update(
        self, *, user_id: uuid.UUID, record_id: uuid.UUID
    ) -> Capture | None:
        stmt = (
            self._scoped_select(user_id)
            .where(Capture.id == record_id)
            .with_for_update()
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_stuck_captures(
        self,
        *,
        pending_before: datetime,
        processing_before: datetime,
        limit: int = 50,
    ) -> list[Capture]:
        from sqlalchemy import and_, or_

        stmt = (
            select(Capture)
            .where(
                or_(
                    and_(
                        Capture.status == "pending",
                        Capture.updated_at < pending_before,
                    ),
                    and_(
                        Capture.status == "processing",
                        Capture.updated_at < processing_before,
                    ),
                )
            )
            .order_by(Capture.updated_at.asc())
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def get_by_idempotency_key(
        self, *, user_id: uuid.UUID, idempotency_key: str
    ) -> Capture | None:
        stmt = self._scoped_select(user_id).where(
            Capture.idempotency_key == idempotency_key
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        user_id: uuid.UUID,
        source_type: str,
        raw_content: str,
        content_hash: str,
        idempotency_key: str | None = None,
        device_id: uuid.UUID | None = None,
        metadata_json: dict[str, Any] | None = None,
    ) -> Capture:
        capture = Capture(
            user_id=user_id,
            device_id=device_id,
            source_type=source_type,
            raw_content=raw_content,
            content_hash=content_hash,
            idempotency_key=idempotency_key,
            status="pending",
            metadata_json=metadata_json or {},
        )
        self._session.add(capture)
        await self._session.flush()
        return capture

    async def list_paginated(
        self,
        *,
        user_id: uuid.UUID,
        status: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Capture], int]:
        base_stmt = self._scoped_select(user_id)
        count_stmt = select(func.count()).select_from(Capture).where(
            Capture.user_id == user_id
        )
        if status:
            base_stmt = base_stmt.where(Capture.status == status)
            count_stmt = count_stmt.where(Capture.status == status)

        items_stmt = (
            base_stmt.order_by(Capture.created_at.desc()).limit(limit).offset(offset)
        )
        items_res = await self._session.execute(items_stmt)
        count_res = await self._session.execute(count_stmt)
        return list(items_res.scalars().all()), int(count_res.scalar_one())

    async def mark_processing(self, capture: Capture) -> Capture:
        capture.status = "processing"
        capture.processing_attempts += 1
        capture.error_message = None
        await self._session.flush()
        return capture

    async def mark_processed(
        self, capture: Capture, *, processed_at: datetime
    ) -> Capture:
        capture.status = "processed"
        capture.processed_at = processed_at
        capture.error_message = None
        await self._session.flush()
        return capture

    async def mark_failed(self, capture: Capture, *, error_message: str) -> Capture:
        capture.status = "failed"
        capture.error_message = error_message[:2000]
        await self._session.flush()
        return capture

    async def reset_for_retry(self, capture: Capture) -> Capture:
        capture.status = "pending"
        capture.error_message = None
        await self._session.flush()
        return capture
