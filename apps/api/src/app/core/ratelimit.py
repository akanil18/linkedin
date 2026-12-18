from redis.asyncio import Redis


async def hit(redis: Redis, key: str, limit: int, window_s: int) -> bool:
    """Count one hit; True while the count in this fixed window is within the limit."""
    count = await redis.incr(key)
    await redis.expire(key, window_s, nx=True)  # only sets a TTL if the key has none
    return count <= limit
