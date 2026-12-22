from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine

from app.core.config import Settings
from app.core.logging import get_logger
from app.database.session import check_database_health
from app.integrations.redis import check_redis_health
from app.schemas.health import DependencyHealth, HealthResponse

logger = get_logger(__name__)


class HealthService:
    """Checks application and backing service health."""

    def __init__(
        self, *, settings: Settings, db_engine: AsyncEngine, redis_client: Redis
    ) -> None:
        self._settings = settings
        self._db_engine = db_engine
        self._redis_client = redis_client

    async def get_health(self) -> HealthResponse:
        db_health = await self._check_db()
        redis_health = await self._check_redis()

        overall_ok = (
            db_health.status == "ok" and redis_health.status == "ok"
        )
        return HealthResponse(
            status="ok" if overall_ok else "degraded",
            app_name=self._settings.app_name,
            version=self._settings.app_version,
            environment=self._settings.environment,
            dependencies={
                "database": db_health,
                "redis": redis_health,
            },
        )

    async def _check_db(self) -> DependencyHealth:
        try:
            ok = await check_database_health(self._db_engine)
            return DependencyHealth(status="ok" if ok else "error")
        except Exception as exc:
            logger.warning("Database health check failed: %s", exc)
            return DependencyHealth(status="error", detail="Database unreachable")

    async def _check_redis(self) -> DependencyHealth:
        try:
            ok = await check_redis_health(self._redis_client)
            return DependencyHealth(status="ok" if ok else "error")
        except Exception as exc:
            logger.warning("Redis health check failed: %s", exc)
            return DependencyHealth(status="error", detail="Redis unreachable")
