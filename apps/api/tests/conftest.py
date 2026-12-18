import os
import uuid
from types import SimpleNamespace

import pytest
import time_machine
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

os.environ.setdefault("MASTER_KEY", "tAXgw_mmE20O99UtyZktXazHfp6q7NC-_ICRZOkPnlA=")  # test-only

from app.core.config import get_settings

# Tests run against the app_test database, on the same server as the dev database.
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = get_settings().database_url.rsplit("/", 1)[0] + "/app_test"
os.environ["REDIS_URL"] = get_settings().redis_url.rsplit("/", 1)[0] + "/15"
get_settings.cache_clear()

from app.core import mailer as mailer_module
from app.core.db import engine, get_session
from app.core.redis import get_redis
from app.core.security import hash_password
from app.invites.service import InviteService
from app.main import create_app
from app.users.models import User


@pytest.fixture(scope="session", autouse=True)
def migrate():
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture(autouse=True)
async def clean_redis():
    """Tests use Redis database 15; empty it so rate-limit counters don't leak between tests."""
    await get_redis().flushdb()


@pytest.fixture
async def db():
    """A session whose work is rolled back after the test."""
    async with engine.connect() as conn:
        await conn.begin()
        session = AsyncSession(
            bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False
        )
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
def login(client, make_user):
    """Create a user (any User fields) and log `client` in as them; returns the User."""

    async def do(**fields):
        user = await make_user(**fields)
        r = await client.post(
            "/api/auth/login", json={"email": user.email, "password": "password123"}
        )
        assert r.status_code == 200
        return user

    return do


@pytest.fixture
def freeze_time():
    """Freeze clock.now(); move it with freeze_time.shift(timedelta(...))."""
    with time_machine.travel("2026-01-01T09:00:00Z", tick=False) as traveller:
        yield traveller


@pytest.fixture(autouse=True)
def mailer(monkeypatch):
    """Record platform emails instead of sending them: mailer.sent is a list of (to, subject, text)."""
    sent = []

    async def fake_send_email(to, subject, text):
        sent.append((to, subject, text))

    monkeypatch.setattr(mailer_module, "send_email", fake_send_email)
    return SimpleNamespace(sent=sent)


@pytest.fixture
def make_invite(db, make_user):
    """Create an invite from a new admin; returns the raw token. Fields as InviteService.create."""

    async def make(**fields):
        admin = await make_user(role="admin")
        _, token = await InviteService(db).create(admin.id, **fields)
        await db.commit()  # ends only the test's savepoint, so a failed request can't undo it
        return token

    return make


@pytest.fixture
async def admin_invite(make_invite):
    return await make_invite()


@pytest.fixture
async def signed_up_user(client, admin_invite):
    """Sign up ravi@x.in through the API; returns the response's user dict."""
    r = await client.post(
        "/api/auth/signup",
        json={
            "invite_token": admin_invite,
            "email": "ravi@x.in",
            "password": "longenough1",
            "name": "Ravi",
        },
    )
    assert r.status_code == 201
    return r.json()["user"]
