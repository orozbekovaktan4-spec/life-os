import uuid
from typing import Any

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings

from app.agent.factory import build_ai_provider, build_embedding_provider
from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.database.session import create_engine, create_session_factory
from app.services.capture_pipeline import CaptureProcessingPipeline

logger = get_logger(__name__)


async def ping_worker(ctx: dict[str, Any]) -> str:
    """Minimal idempotent background job for verifying ARQ worker health."""
    logger.info("ARQ worker ping executed")
    return "pong"


async def process_capture_job(
    ctx: dict[str, Any], capture_id: str, user_id: str
) -> str:
    """ARQ background job that runs the CaptureProcessingPipeline."""
    pipeline: CaptureProcessingPipeline = ctx["pipeline"]
    capture = await pipeline.process_capture(
        capture_id=uuid.UUID(capture_id),
        user_id=uuid.UUID(user_id),
    )
    return capture.status


async def recover_stuck_captures(ctx: dict[str, Any]) -> int:
    """Periodic recovery job for captures left pending (e.g. Redis outage) or stale processing."""
    from datetime import UTC, datetime, timedelta
    from app.repositories.capture_repository import CaptureRepository

    session_factory = ctx["session_factory"]
    pool: ArqRedis = ctx["redis"]
    now = datetime.now(UTC)
    pending_before = now - timedelta(seconds=60)
    processing_before = now - timedelta(minutes=5)

    recovered = 0
    async with session_factory() as session:
        repo = CaptureRepository(session)
        stuck = await repo.list_stuck_captures(
            pending_before=pending_before,
            processing_before=processing_before,
        )
        for capture in stuck:
            if capture.status == "processing":
                await repo.reset_for_retry(capture)
            await enqueue_capture_processing(
                pool,
                capture.id,
                capture.user_id,
                attempt=capture.processing_attempts,
            )
            recovered += 1
        if recovered:
            await session.commit()
            logger.info(
                "Recovered stuck captures",
                extra={"extra_fields": {"count": recovered}},
            )
    return recovered


async def startup(ctx: dict[str, Any]) -> None:
    """Initialize shared engine, session factory, and AI providers for ARQ worker."""
    settings = get_settings()
    engine = create_engine(settings)
    session_factory = create_session_factory(engine)
    ai_provider = build_ai_provider(settings)
    embedding_provider = build_embedding_provider(settings)

    ctx["settings"] = settings
    ctx["db_engine"] = engine
    ctx["session_factory"] = session_factory
    ctx["pipeline"] = CaptureProcessingPipeline(
        session_factory=session_factory,
        ai_provider=ai_provider,
        embedding_provider=embedding_provider,
    )


async def shutdown(ctx: dict[str, Any]) -> None:
    engine = ctx.get("db_engine")
    if engine is not None:
        await engine.dispose()


async def create_arq_pool(settings: Settings) -> ArqRedis:
    """Create an ARQ Redis connection pool for enqueuing background jobs."""
    return await create_pool(RedisSettings.from_dsn(settings.redis_url))


async def enqueue_capture_processing(
    pool: ArqRedis,
    capture_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    attempt: int = 0,
) -> None:
    """Enqueue capture processing job with deterministic job_id for idempotency."""
    await pool.enqueue_job(
        "process_capture_job",
        str(capture_id),
        str(user_id),
        _job_id=f"capture:{capture_id}:attempt:{attempt}",
    )


class WorkerSettings:
    """ARQ worker configuration for retryable background jobs."""

    from arq import cron

    functions = [ping_worker, process_capture_job]
    cron_jobs = [cron(recover_stuck_captures, second=0)]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    max_tries = 3
    retry_jobs = True
