import uuid
from typing import Generic, TypeVar

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.base import Base

ModelT = TypeVar("ModelT", bound=Base)


class UserScopedRepository(Generic[ModelT]):
    """Base repository enforcing explicit user_id ownership scoping on queries."""

    model: type[ModelT]

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def _scoped_select(self, user_id: uuid.UUID) -> Select[tuple[ModelT]]:
        return select(self.model).where(self.model.user_id == user_id)  # type: ignore[attr-defined]

    async def get_for_user(
        self, *, user_id: uuid.UUID, record_id: uuid.UUID
    ) -> ModelT | None:
        stmt = self._scoped_select(user_id).where(self.model.id == record_id)  # type: ignore[attr-defined]
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def list_for_user(
        self, *, user_id: uuid.UUID, limit: int = 50, offset: int = 0
    ) -> list[ModelT]:
        stmt = self._scoped_select(user_id).limit(limit).offset(offset)
        result = await self._session.execute(stmt)
        return list(result.scalars().all())
