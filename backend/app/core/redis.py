"""Shared, bounded Redis connection pool for the API and ARQ producer."""

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings

from app.core.config import settings


redis_pool: ArqRedis | None = None


def get_arq_redis_settings() -> RedisSettings:
    """Build ARQ settings with explicit connection limits and retry bounds."""
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    redis_settings.max_connections = settings.redis_max_connections
    redis_settings.conn_timeout = settings.redis_connect_timeout_seconds
    redis_settings.conn_retries = settings.redis_connect_retries
    redis_settings.conn_retry_delay = settings.redis_connect_retry_delay_seconds
    redis_settings.retry_on_timeout = True
    return redis_settings


async def open_redis_pool() -> ArqRedis:
    """Open one shared API pool instead of creating a pool for every queued request."""
    global redis_pool
    if redis_pool is None:
        redis_pool = await create_pool(get_arq_redis_settings())
    return redis_pool


def get_redis_pool() -> ArqRedis:
    if redis_pool is None:
        raise RuntimeError("Redis pool has not been initialized")
    return redis_pool


async def close_redis_pool() -> None:
    global redis_pool
    if redis_pool is not None:
        await redis_pool.aclose()
        redis_pool = None
