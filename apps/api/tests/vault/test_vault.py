from types import SimpleNamespace

import httpx
import litellm
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.db import get_session
from app.main import create_app
from app.vault import service
from app.vault.models import Credential

OPENAI = {
    "provider": "openai",
    "label": "Main",
    "secret": "sk-test-1234abcd",
    "config": {"model": "gpt-4o-mini"},
}


async def add(client, **fields):
    r = await client.post("/api/vault/credentials", json={**OPENAI, **fields})
    assert r.status_code == 201, r.text
    return r.json()["credential"]


async def test_api_never_returns_secret(client, login):
    await login()
    r = await client.post("/api/vault/credentials", json=OPENAI)
    body = r.json()["credential"]
    assert "secret" not in body and "secret_enc" not in body
    assert body["last4"] == "abcd" and body["status"] == "untested"
    assert "sk-test" not in r.text
    r = await client.get("/api/vault/credentials")
    assert [c["id"] for c in r.json()["credentials"]] == [body["id"]]
    assert "sk-test" not in r.text


async def test_secret_stored_encrypted(client, db, login):
    user = await login()
    cred = await add(client)
    row = await db.scalar(select(Credential).where(Credential.id == cred["id"]))
    assert row.secret_enc != "sk-test-1234abcd" and "sk-test" not in row.secret_enc
    assert await service.get_secret(db, user.id, row.id) == "sk-test-1234abcd"


async def test_unknown_provider_rejected(client, login):
    await login()
    r = await client.post("/api/vault/credentials", json={**OPENAI, "provider": "nope"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_request"


async def test_update_and_delete(client, login):
    await login()
    cred = await add(client)
    r = await client.patch(
        f"/api/vault/credentials/{cred['id']}", json={"label": "New", "secret": "sk-new-9999wxyz"}
    )
    assert r.status_code == 200
    body = r.json()["credential"]
    assert body["label"] == "New" and body["last4"] == "wxyz" and "sk-new" not in r.text
    assert (await client.delete(f"/api/vault/credentials/{cred['id']}")).status_code == 200
    assert (await client.get("/api/vault/credentials")).json()["credentials"] == []


async def test_other_user_cannot_see_or_test_credential(client, db, login, make_user):
    await login()
    cred = await add(client)
    other_user = await make_user()
    app = create_app()
    app.dependency_overrides[get_session] = lambda: db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as other:
        r = await other.post(
            "/api/auth/login", json={"email": other_user.email, "password": "password123"}
        )
        assert r.status_code == 200
        assert (await other.get("/api/vault/credentials")).json()["credentials"] == []
        url = f"/api/vault/credentials/{cred['id']}"
        for r in (
            await other.post(f"{url}/test"),
            await other.patch(url, json={"label": "x"}),
            await other.delete(url),
        ):
            assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


async def test_test_endpoint_records_ok_and_failed(client, login, monkeypatch):
    await login()
    cred = await add(client)
    calls = []

    async def ok(**kwargs):
        calls.append(kwargs)
        message = SimpleNamespace(content="ok")
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    monkeypatch.setattr(litellm, "acompletion", ok)
    r = await client.post(f"/api/vault/credentials/{cred['id']}/test")
    body = r.json()["credential"]
    assert body["status"] == "ok" and body["last_tested_at"] and body["last_error"] is None
    assert calls[0]["model"] == "openai/gpt-4o-mini" and calls[0]["api_key"] == "sk-test-1234abcd"
    assert calls[0]["timeout"] == 30

    async def bad(**kwargs):
        raise litellm.AuthenticationError("bad key sk-test-1234abcd", "openai", "gpt-4o-mini")

    monkeypatch.setattr(litellm, "acompletion", bad)
    r = await client.post(f"/api/vault/credentials/{cred['id']}/test")
    body = r.json()["credential"]
    assert body["status"] == "failed" and body["last_error"]
    assert "sk-test" not in r.text


async def test_rate_limit_and_other_llm_errors(client, login, monkeypatch):
    await login()
    cred = await add(client)
    url = f"/api/vault/credentials/{cred['id']}/test"

    async def limited(**kwargs):
        raise litellm.RateLimitError("slow down", "openai", "gpt-4o-mini")

    monkeypatch.setattr(litellm, "acompletion", limited)
    assert "too many" in (await client.post(url)).json()["credential"]["last_error"].lower()

    async def broken(**kwargs):
        raise litellm.APIConnectionError("down", "openai", "gpt-4o-mini")

    monkeypatch.setattr(litellm, "acompletion", broken)
    assert "reach" in (await client.post(url)).json()["credential"]["last_error"].lower()


async def test_github_test(client, login, monkeypatch):
    await login()
    cred = await add(client, provider="github", secret="ghp_abcdefgh", config={})
    seen = {}

    async def fake_get(self, url, headers=None, **kwargs):
        seen["url"], seen["auth"] = url, headers["Authorization"]
        return httpx.Response(200, json={"login": "asha"})

    monkeypatch.setattr(httpx.AsyncClient, "get", fake_get)
    r = await client.post(f"/api/vault/credentials/{cred['id']}/test")
    assert r.json()["credential"]["status"] == "ok"
    assert seen == {"url": "https://api.github.com/user", "auth": "Bearer ghp_abcdefgh"}

    async def denied(self, url, headers=None, **kwargs):
        return httpx.Response(401, json={"message": "Bad credentials"})

    monkeypatch.setattr(httpx.AsyncClient, "get", denied)
    r = await client.post(f"/api/vault/credentials/{cred['id']}/test")
    assert r.json()["credential"]["status"] == "failed"


async def test_untested_provider(client, login):
    await login()
    cred = await add(client, provider="hunter", secret="hunterkey1", config={})
    r = await client.post(f"/api/vault/credentials/{cred['id']}/test")
    body = r.json()["credential"]
    assert body["status"] == "untested"
    assert body["last_error"] == "Testing for this provider arrives in a later update."


async def test_short_secret_has_no_last4(client, login):
    await login()
    r = await client.post("/api/vault/credentials", json={**OPENAI, "secret": "abc123"})
    assert r.json()["credential"]["last4"] == "" and "abc123" not in r.text
