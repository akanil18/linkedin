import uuid

import pytest
from sqlalchemy.orm import Mapped

from app.core.db import Base, IdMixin, TimestampMixin
from app.core.scoped import UserScopedRepo


class _Thing(IdMixin, TimestampMixin, Base):
    __tablename__ = "test_things"
    user_id: Mapped[uuid.UUID]
    name: Mapped[str]


@pytest.fixture
async def Thing(db):
    # Created inside the test transaction, so it is rolled back afterwards.
    await db.run_sync(lambda s: _Thing.__table__.create(s.connection()))
    return _Thing


async def test_scoped_repo_never_returns_other_users_rows(db, make_user, Thing):
    a, b = await make_user(), await make_user()
    t = await UserScopedRepo[Thing](db, a.id).add(Thing(name="x"))
    assert await UserScopedRepo[Thing](db, b.id).get(t.id) is None
    assert await UserScopedRepo[Thing](db, b.id).list() == []
    assert await UserScopedRepo[Thing](db, b.id).delete(t.id) is False


async def test_scoped_repo_works_for_owner(db, make_user, Thing):
    a = await make_user()
    repo = UserScopedRepo[Thing](db, a.id)
    t = await repo.add(Thing(name="x"))
    assert t.user_id == a.id
    assert await repo.get(t.id) is t
    assert await repo.list(name="x") == [t]
    assert await repo.list(name="y") == []
    assert await repo.delete(t.id) is True
    assert await repo.get(t.id) is None
