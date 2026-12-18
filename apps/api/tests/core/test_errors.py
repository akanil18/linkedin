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
    assert r.json()["error"]["code"] == "method_not_allowed"


async def test_unknown_route_uses_standard_shape(client):
    r = await client.get("/api/nope")
    assert r.status_code == 404
    assert r.json() == {"error": {"code": "not_found", "message": "Not found."}}


async def test_invalid_body_uses_standard_shape():
    app = create_app()

    @app.post("/echo")
    async def echo(body: dict[str, int]):
        return body

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        r = await c.post("/echo", json={"a": "not a number"})
    assert r.status_code == 422
    assert r.json() == {
        "error": {"code": "invalid_request", "message": "Some fields are missing or invalid."}
    }
