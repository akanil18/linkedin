import uuid

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters import llm
from app.core import clock
from app.core.crypto import decrypt, encrypt
from app.core.errors import AppError
from app.core.scoped import UserScopedRepo
from app.vault.models import LLM_PROVIDERS, Credential


def repo(db: AsyncSession, user_id: uuid.UUID) -> UserScopedRepo:
    return UserScopedRepo[Credential](db, user_id)


async def get_credential(db: AsyncSession, user_id: uuid.UUID, id: uuid.UUID) -> Credential:
    cred = await repo(db, user_id).get(id)
    if cred is None:
        raise AppError("not_found", "Not found.", 404)
    return cred


def set_secret(cred: Credential, secret: str) -> None:
    cred.secret_enc = encrypt(secret)
    cred.last4 = secret[-4:] if len(secret) >= 12 else ""
    cred.status, cred.last_tested_at, cred.last_error = "untested", None, None


async def add_credential(
    db: AsyncSession, user_id: uuid.UUID, provider: str, label: str, secret: str, config: dict
) -> Credential:
    cred = Credential(provider=provider, label=label, config=config)
    set_secret(cred, secret)
    await repo(db, user_id).add(cred)
    await db.commit()
    return cred


async def update_credential(
    db: AsyncSession,
    user_id: uuid.UUID,
    id: uuid.UUID,
    label: str | None = None,
    secret: str | None = None,
    config: dict | None = None,
) -> Credential:
    cred = await get_credential(db, user_id, id)
    if label is not None:
        cred.label = label
    if config is not None:
        cred.config = config
    if secret is not None:
        set_secret(cred, secret)
    await db.commit()
    return cred


async def delete_credential(db: AsyncSession, user_id: uuid.UUID, id: uuid.UUID) -> None:
    if not await repo(db, user_id).delete(id):
        raise AppError("not_found", "Not found.", 404)
    await db.commit()


async def list_credentials(db: AsyncSession, user_id: uuid.UUID) -> list[Credential]:
    return sorted(await repo(db, user_id).list(), key=lambda c: c.created_at)


async def get_secret(db: AsyncSession, user_id: uuid.UUID, credential_id: uuid.UUID) -> str:
    return decrypt((await get_credential(db, user_id, credential_id)).secret_enc)


async def check_github(token: str) -> None:
    async with httpx.AsyncClient(timeout=10) as client:
        r = await client.get(
            "https://api.github.com/user", headers={"Authorization": f"Bearer {token}"}
        )
    if r.status_code != 200:
        raise AppError("github_auth_failed", "GitHub rejected this token.")


async def test_credential(
    db: AsyncSession, user_id: uuid.UUID, credential_id: uuid.UUID
) -> Credential:
    cred = await get_credential(db, user_id, credential_id)
    secret = decrypt(cred.secret_enc)
    status, error = "ok", None
    try:
        if cred.provider in LLM_PROVIDERS:
            messages = [{"role": "user", "content": "Say ok."}]
            await llm.complete(cred.provider, secret, cred.config, messages, max_tokens=1)
        elif cred.provider == "github":
            await check_github(secret)
        else:
            status, error = "untested", "Testing for this provider arrives in a later update."
    except httpx.HTTPError:
        status, error = "failed", "Couldn't reach GitHub."
    except AppError as e:
        status, error = "failed", e.message
    cred.status, cred.last_error = status, error
    cred.last_tested_at = clock.now()
    await db.commit()
    return cred
