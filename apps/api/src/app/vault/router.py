import uuid
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.auth.deps import CurrentUser, Db
from app.vault import service
from app.vault.models import PROVIDERS, Credential

router = APIRouter(prefix="/api/vault/credentials")

Provider = Literal[tuple(sorted(PROVIDERS))]


class CredentialIn(BaseModel):
    provider: Provider
    label: str = Field(min_length=1)
    secret: str = Field(min_length=4)
    config: dict = {}


class CredentialPatch(BaseModel):
    label: str | None = Field(None, min_length=1)
    secret: str | None = Field(None, min_length=4)
    config: dict | None = None


def credential_out(c: Credential) -> dict:
    return {
        "id": str(c.id),
        "provider": c.provider,
        "label": c.label,
        "config": c.config,
        "last4": c.last4,
        "status": c.status,
        "last_tested_at": c.last_tested_at,
        "last_error": c.last_error,
        "created_at": c.created_at,
    }


@router.get("")
async def list_credentials(db: Db, user: CurrentUser):
    return {"credentials": [credential_out(c) for c in await service.list_credentials(db, user.id)]}


@router.post("", status_code=201)
async def add_credential(body: CredentialIn, db: Db, user: CurrentUser):
    cred = await service.add_credential(db, user.id, **body.model_dump())
    return {"credential": credential_out(cred)}


@router.patch("/{id}")
async def update_credential(id: uuid.UUID, body: CredentialPatch, db: Db, user: CurrentUser):
    cred = await service.update_credential(db, user.id, id, **body.model_dump())
    return {"credential": credential_out(cred)}


@router.delete("/{id}")
async def delete_credential(id: uuid.UUID, db: Db, user: CurrentUser):
    await service.delete_credential(db, user.id, id)
    return {"ok": True}


@router.post("/{id}/test")
async def test_credential(id: uuid.UUID, db: Db, user: CurrentUser):
    return {"credential": credential_out(await service.test_credential(db, user.id, id))}
