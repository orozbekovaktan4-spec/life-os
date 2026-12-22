import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


class UserRepository:
    """Data-access repository for User entities."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        result = await self._session.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def get_by_external_auth_id(self, external_auth_id: str) -> User | None:
        result = await self._session.execute(
            select(User).where(User.external_auth_id == external_auth_id)
        )
        return result.scalar_one_or_none()

    async def create(
        self,
        *,
        external_auth_id: str,
        email: str,
        display_name: str | None = None,
    ) -> User:
        user = User(
            external_auth_id=external_auth_id,
            email=email,
            display_name=display_name,
        )
        self._session.add(user)
        await self._session.flush()
        return user
