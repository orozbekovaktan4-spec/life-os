from collections.abc import AsyncGenerator

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.factory import build_ai_provider, build_embedding_provider
from app.core.config import Settings
from app.database.session import create_engine, create_session_factory
from app.integrations.arq import create_arq_pool
from app.integrations.auth import build_auth_provider
from app.integrations.redis import create_redis_client
from app.main import create_app


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        environment="test",
        debug=True,
        dev_auth_enabled=True,
        supabase_jwt_secret=None,
        ai_provider="mock",
    )


@pytest.fixture
async def client(test_settings: Settings) -> AsyncGenerator[AsyncClient, None]:
    app = create_app(test_settings)
    db_engine = create_engine(test_settings)
    session_factory = create_session_factory(db_engine)
    redis_client = create_redis_client(test_settings)
    arq_pool = await create_arq_pool(test_settings)
    auth_provider = build_auth_provider(test_settings)
    embedding_provider = build_embedding_provider(test_settings)
    ai_provider = build_ai_provider(test_settings)

    app.state.settings = test_settings
    app.state.db_engine = db_engine
    app.state.session_factory = session_factory
    app.state.redis_client = redis_client
    app.state.arq_pool = arq_pool
    app.state.auth_provider = auth_provider
    app.state.embedding_provider = embedding_provider
    app.state.ai_provider = ai_provider

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://testserver",
        ) as async_client:
            yield async_client
    finally:
        await arq_pool.aclose()
        await redis_client.aclose()
        await db_engine.dispose()


@pytest.fixture
async def db_session(test_settings: Settings) -> AsyncGenerator[AsyncSession, None]:
    engine = create_engine(test_settings)
    session_factory = create_session_factory(engine)
    async with session_factory() as session:
        try:
            yield session
        finally:
            await session.rollback()
    await engine.dispose()
