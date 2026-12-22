from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.agent.factory import build_ai_provider, build_embedding_provider
from app.api.v1.endpoints.health import router as health_router
from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.database.session import create_engine, create_session_factory
from app.integrations.arq import create_arq_pool
from app.integrations.auth import build_auth_provider
from app.integrations.redis import create_redis_client


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory for the LIFE OS FastAPI backend."""
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.log_level)
    logger = get_logger(__name__)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        db_engine = create_engine(resolved_settings)
        session_factory = create_session_factory(db_engine)
        redis_client = create_redis_client(resolved_settings)
        arq_pool = await create_arq_pool(resolved_settings)
        auth_provider = build_auth_provider(resolved_settings)
        embedding_provider = build_embedding_provider(resolved_settings)
        ai_provider = build_ai_provider(resolved_settings)

        app.state.settings = resolved_settings
        app.state.db_engine = db_engine
        app.state.session_factory = session_factory
        app.state.redis_client = redis_client
        app.state.arq_pool = arq_pool
        app.state.auth_provider = auth_provider
        app.state.embedding_provider = embedding_provider
        app.state.ai_provider = ai_provider

        logger.info(
            "LIFE OS backend initialized",
            extra={
                "extra_fields": {
                    "environment": resolved_settings.environment,
                    "version": resolved_settings.app_version,
                }
            },
        )
        try:
            yield
        finally:
            await arq_pool.aclose()
            await redis_client.aclose()
            await db_engine.dispose()
            logger.info("LIFE OS backend shutdown complete")

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        debug=resolved_settings.debug,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_exception_handlers(app)

    # Root health endpoint (GET /health) and versioned API (GET /api/v1/health, ...)
    app.include_router(health_router)
    app.include_router(api_v1_router)

    return app


app = create_app()
