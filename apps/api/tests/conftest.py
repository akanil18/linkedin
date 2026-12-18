import os

import pytest
import time_machine
from httpx import ASGITransport, AsyncClient

from app.core.config import get_settings

# Tests run against the app_test database, on the same server as the dev database.
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = get_settings().database_url.rsplit("/", 1)[0] + "/app_test"
os.environ.setdefault("MASTER_KEY", "dGVzdC1tYXN0ZXIta2V5LTMyLWJ5dGVzLWxvbmchISE=")
get_settings.cache_clear()

from app.main import create_app


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test") as c:
        yield c


@pytest.fixture
def freeze_time():
    """Freeze clock.now(); move it with freeze_time.shift(timedelta(...))."""
    with time_machine.travel("2026-01-01T09:00:00Z", tick=False) as traveller:
        yield traveller
