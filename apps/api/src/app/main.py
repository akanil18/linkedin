from contextlib import asynccontextmanager

from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    redis = Redis.from_url(settings.redis_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        await redis.aclose()
        await engine.dispose()

    app = FastAPI(lifespan=lifespan)

    @app.get("/api/health")
    async def health():
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        await redis.ping()
        return {"status": "ok", "db": "ok", "redis": "ok"}

    return app
