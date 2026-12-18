from datetime import timedelta

import pytest

from app.core import clock
from app.core.errors import AppError
from app.core.security import hash_token
from app.invites.service import InviteService


async def test_create_stores_only_hash_and_normalised_email(db, make_user):
    admin = await make_user(role="admin")
    invite, token = await InviteService(db).create(admin.id, email=" Asha@X.in ", note="friend")
    assert invite.token_hash == hash_token(token) != token
    assert (invite.email, invite.note, invite.created_by) == ("asha@x.in", "friend", admin.id)


async def test_consume_marks_used_once(db, make_user):
    admin, user = await make_user(role="admin"), await make_user()
    invite, token = await InviteService(db).create(admin.id)
    await InviteService(db).consume(token, user.email, user.id)
    await db.refresh(invite)
    assert invite.used_by == user.id and invite.used_at is not None
    with pytest.raises(AppError) as e:
        await InviteService(db).consume(token, user.email, user.id)
    assert e.value.code == "invite_invalid"


async def test_consume_rejects_expired_and_revoked(db, make_user, freeze_time):
    admin, user = await make_user(role="admin"), await make_user()
    service = InviteService(db)
    _, expiring = await service.create(admin.id, expires_at=clock.now() + timedelta(minutes=5))
    revoked_invite, revoked = await service.create(admin.id)
    await service.revoke(revoked_invite.id)
    freeze_time.shift(timedelta(minutes=6))
    for token in (expiring, revoked):
        with pytest.raises(AppError):
            await service.consume(token, user.email, user.id)
