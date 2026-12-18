from app.core import ratelimit
from app.core.redis import get_redis


async def test_hit_counts_within_limit_and_key_has_ttl():
    redis = get_redis()
    assert await ratelimit.hit(redis, "t", 2, 60)
    assert 0 < await redis.ttl("t") <= 60
    assert await ratelimit.hit(redis, "t", 2, 60)
    assert not await ratelimit.hit(redis, "t", 2, 60)


async def test_hit_repairs_key_without_ttl():
    redis = get_redis()
    await redis.set("t", 3)  # e.g. left behind by a crash between INCR and EXPIRE
    await ratelimit.hit(redis, "t", 5, 60)
    assert 0 < await redis.ttl("t") <= 60
