import os
import uuid

import pytest
import time_machine
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

os.environ.setdefault("MASTER_KEY", "dGVzdC1tYXN0ZXIta2V5LTMyLWJ5dGVzLWxvbmchISE=")

from app.core.config import get_settings

# Tests run against the app_test database, on the same server as the dev database.
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = get_settings().database_url.rsplit("/", 1)[0] + "/app_test"
get_settings.cache_clear()

from app.core.db import engine, get_session
from app.core.security import hash_password
from app.main import create_app
from app.users.models import User


@pytest.fixture(scope="session", autouse=True)
def migrate():
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture
async def db():
    """A session whose work is rolled back after the test."""
    async with engine.connect() as conn:
        await conn.begin()
        session = AsyncSession(bind=conn, join_transaction_mode="create_savepoint")
        yield session
        await session.close()
        await conn.rollback()


@pytest.fixture
async def client(db):
    app = create_app()
    app.dependency_overrides[get_session] = lambda: db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest.fixture
def make_user(db):
    """Create a User; any column can be overridden, e.g. make_user(role="admin")."""

    async def make(**fields):
        fields.setdefault("email", f"{uuid.uuid4()}@example.com")
        fields.setdefault("password_hash", hash_password("password123"))
        fields.setdefault("name", "Test User")
        user = User(**fields)
        db.add(user)
        await db.flush()
        return user

    return make


@pytest.fixture
def freeze_time():
    """Freeze clock.now(); move it with freeze_time.shift(timedelta(...))."""
    with time_machine.travel("2026-01-01T09:00:00Z", tick=False) as traveller:
        yield traveller
