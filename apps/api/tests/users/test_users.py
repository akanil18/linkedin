import pytest

from app.core.errors import AppError
from app.core.security import hash_password
from app.users.repo import UserRepo


async def test_create_sets_defaults(db):
    u = await UserRepo(db).create(" Asha@Gmail.com ", hash_password("x" * 10), "Asha")
    assert u.email == "asha@gmail.com"
    assert (u.role, u.status, u.timezone) == ("user", "active", "Asia/Kolkata")
    assert (u.work_start.isoformat(), u.work_end.isoformat()) == ("09:30:00", "19:00:00")
    assert u.failed_logins == 0 and u.email_verified_at is None
    assert await UserRepo(db).by_id(u.id) is u


async def test_by_email_ignores_case_and_spaces(db):
    await UserRepo(db).create("asha@gmail.com", hash_password("x" * 10), "Asha")
    assert (await UserRepo(db).by_email(" ASHA@gmail.com ")) is not None
    assert (await UserRepo(db).by_email("other@gmail.com")) is None


async def test_duplicate_email_any_case_rejected(db):
    await UserRepo(db).create("a@b.com", hash_password("x" * 10), "A")
    with pytest.raises(AppError) as e:
        await UserRepo(db).create("A@B.com", hash_password("x" * 10), "A2")
    assert e.value.code == "email_taken" and e.value.status == 409
