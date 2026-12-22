import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.chat import ChatMessage, ChatSession


class ChatRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_session(self, *, user_id: uuid.UUID) -> ChatSession:
        chat = ChatSession(user_id=user_id, status="active")
        self._session.add(chat)
        await self._session.flush()
        return chat

    async def get_session(
        self, *, user_id: uuid.UUID, session_id: uuid.UUID, with_messages: bool = False
    ) -> ChatSession | None:
        stmt = select(ChatSession).where(
            ChatSession.id == session_id, ChatSession.user_id == user_id
        )
        if with_messages:
            stmt = stmt.options(selectinload(ChatSession.messages))
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def list_sessions(
        self, *, user_id: uuid.UUID, limit: int, offset: int
    ) -> tuple[list[ChatSession], int]:
        stmt = (
            select(ChatSession)
            .where(ChatSession.user_id == user_id)
            .order_by(ChatSession.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
        count = select(func.count()).select_from(ChatSession).where(ChatSession.user_id == user_id)
        rows = await self._session.execute(stmt)
        total = await self._session.scalar(count)
        return list(rows.scalars().all()), int(total or 0)

    async def recent_messages(
        self, *, user_id: uuid.UUID, session_id: uuid.UUID, limit: int = 12
    ) -> list[ChatMessage]:
        stmt = (
            select(ChatMessage)
            .where(ChatMessage.user_id == user_id, ChatMessage.session_id == session_id)
            .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
            .limit(limit)
        )
        rows = await self._session.execute(stmt)
        return list(reversed(rows.scalars().all()))

    async def add_message(
        self,
        *,
        user_id: uuid.UUID,
        chat: ChatSession,
        role: str,
        content: str,
        metadata_json: dict[str, object] | None = None,
    ) -> ChatMessage:
        message = ChatMessage(
            user_id=user_id,
            session_id=chat.id,
            role=role,
            content=content,
            metadata_json=metadata_json or {},
        )
        self._session.add(message)
        await self._session.flush()
        return message
