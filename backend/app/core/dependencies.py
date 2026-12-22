import uuid
from collections.abc import AsyncGenerator
from typing import Annotated

from arq.connections import ArqRedis
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.agent.base import AIProvider, EmbeddingProvider
from app.core.config import Settings
from app.core.errors import AuthenticationError
from app.database.session import get_db_session
from app.integrations.arq import enqueue_capture_processing
from app.integrations.auth import AuthProvider
from app.models.user import User
from app.repositories.capture_repository import CaptureRepository
from app.repositories.chat_repository import ChatRepository
from app.repositories.memory_repository import MemoryRepository
from app.repositories.user_repository import UserRepository
from app.services.auth_service import AuthService
from app.services.capture_service import CaptureService
from app.services.chat_service import ChatService
from app.services.health_service import HealthService
from app.services.memory_service import MemoryEngineService

_bearer_scheme = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_db_engine(request: Request) -> AsyncEngine:
    return request.app.state.db_engine


def get_redis_client(request: Request) -> Redis:
    return request.app.state.redis_client


def get_arq_pool(request: Request) -> ArqRedis:
    return request.app.state.arq_pool


def get_auth_provider(request: Request) -> AuthProvider:
    return request.app.state.auth_provider


def get_embedding_provider(request: Request) -> EmbeddingProvider:
    return request.app.state.embedding_provider


def get_ai_provider(request: Request) -> AIProvider:
    return request.app.state.ai_provider


async def get_db(request: Request) -> AsyncGenerator[AsyncSession, None]:
    session_factory: async_sessionmaker[AsyncSession] = (
        request.app.state.session_factory
    )
    async for session in get_db_session(session_factory):
        yield session


def get_health_service(
    settings: Annotated[Settings, Depends(get_app_settings)],
    db_engine: Annotated[AsyncEngine, Depends(get_db_engine)],
    redis_client: Annotated[Redis, Depends(get_redis_client)],
) -> HealthService:
    return HealthService(
        settings=settings,
        db_engine=db_engine,
        redis_client=redis_client,
    )


def get_auth_service(
    auth_provider: Annotated[AuthProvider, Depends(get_auth_provider)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AuthService:
    return AuthService(
        auth_provider=auth_provider,
        user_repository=UserRepository(db),
    )


def get_capture_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    arq_pool: Annotated[ArqRedis, Depends(get_arq_pool)],
) -> CaptureService:
    async def _enqueue(capture_id: uuid.UUID, user_id: uuid.UUID) -> None:
        await enqueue_capture_processing(arq_pool, capture_id, user_id)

    return CaptureService(
        session=db,
        capture_repository=CaptureRepository(db),
        enqueue_capture=_enqueue,
    )


def get_memory_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    embedding_provider: Annotated[EmbeddingProvider, Depends(get_embedding_provider)],
) -> MemoryEngineService:
    return MemoryEngineService(
        memory_repository=MemoryRepository(db),
        embedding_provider=embedding_provider,
    )


def get_chat_service(
    db: Annotated[AsyncSession, Depends(get_db)],
    memory_service: Annotated[MemoryEngineService, Depends(get_memory_service)],
    ai_provider: Annotated[AIProvider, Depends(get_ai_provider)],
) -> ChatService:
    return ChatService(
        repository=ChatRepository(db),
        memory_service=memory_service,
        ai_provider=ai_provider,
    )


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> User:
    """Authenticate and return the current user from a verified bearer token.

    Never reads or trusts user_id from request bodies or query parameters.
    """
    if credentials is None or not credentials.credentials:
        raise AuthenticationError("Missing Authorization bearer token.")
    return await auth_service.authenticate_token(credentials.credentials)
