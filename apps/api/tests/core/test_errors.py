import pytest
from httpx import ASGITransport, AsyncClient

from app.core.errors import AppError
from app.main import create_app


@pytest.fixture
async def client_with_failing_route():
    app = create_app()

    @app.get("/boom")
    async def boom():
        raise AppError("conflict_thing", "Thing already exists.", 409)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def test_app_error_renders_standard_shape(client_with_failing_route):
    r = await client_with_failing_route.get("/boom")
    assert r.status_code == 409
    assert r.json() == {"error": {"code": "conflict_thing", "message": "Thing already exists."}}


async def test_form_post_rejected_with_415(client):
    r = await client.post("/api/health", data={"a": "b"})
    assert r.status_code == 415 and r.json()["error"]["code"] == "json_required"


async def test_json_post_passes_guard(client):
    r = await client.post("/api/health", json={"a": "b"})
    assert r.status_code == 405
