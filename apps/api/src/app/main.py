from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from sqlalchemy import text
from starlette.exceptions import HTTPException

from app.account.router import router as account_router
from app.activity.router import router as activity_router
from app.admin.router import router as admin_router
from app.auth.router import router as auth_router
from app.core.db import engine
from app.core.errors import (
    AppError,
    app_error_handler,
    error_response,
    http_error_handler,
    unhandled_error_handler,
    validation_error_handler,
)
from app.core.redis import get_redis
from app.events import router as events_router
from app.notifications.router import router as notifications_router
from app.vault.router import router as vault_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await get_redis().aclose()
    await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(lifespan=lifespan)
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(HTTPException, http_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)

    @app.middleware("http")
    async def json_only(request: Request, call_next):
        has_body = request.headers.get("content-length", "0") != "0" or (
            "transfer-encoding" in request.headers
        )
        if (
            request.method in ("POST", "PUT", "PATCH", "DELETE")
            and has_body
            and not request.headers.get("content-type", "").startswith("application/json")
        ):
            return error_response("json_required", "Send the request as JSON.", 415)
        return await call_next(request)

    app.include_router(auth_router)
    app.include_router(admin_router)
    app.include_router(vault_router)
    app.include_router(activity_router)
    app.include_router(notifications_router)
    app.include_router(events_router)
    app.include_router(account_router)

    @app.get("/api/health")
    async def health():
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        await get_redis().ping()
        return {"status": "ok", "db": "ok", "redis": "ok"}

    return app
