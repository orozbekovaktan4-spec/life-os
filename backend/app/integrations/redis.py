from redis.asyncio import Redis

from app.core.config import Settings


def create_redis_client(settings: Settings) -> Redis:
    """Create an async Redis client from application settings."""
    return Redis.from_url(
        settings.redis_url,
        encoding="utf-8",
        decode_responses=True,
    )


async def check_redis_health(client: Redis) -> bool:
    """Verify Redis connectivity with PING."""
    return bool(await client.ping())
