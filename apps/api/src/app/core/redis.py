from redis.asyncio import Redis

from app.core.config import get_settings

_redis = Redis.from_url(get_settings().redis_url)


def get_redis() -> Redis:
    return _redis
