from redis.asyncio import Redis


async def hit(redis: Redis, key: str, limit: int, window_s: int) -> bool:
    """Count one hit; True while the count in this fixed window is within the limit."""
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, window_s)
    return count <= limit
