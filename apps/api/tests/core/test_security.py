import pytest

from app.core.errors import AppError
from app.core.security import (
    hash_password,
    hash_token,
    new_token,
    normalize_email,
    validate_password,
    verify_password,
)


def test_normalize_email():
    assert normalize_email("  Asha@Gmail.COM ") == "asha@gmail.com"


def test_password_round_trip_and_policy():
    h = hash_password("correct horse")
    assert h.startswith("$argon2id$")
    assert verify_password("correct horse", h)
    assert not verify_password("wrong horse", h)
    assert not verify_password("x", "not-a-hash")
    validate_password("x" * 10)
    with pytest.raises(AppError) as e:
        validate_password("short")
    assert e.value.code == "weak_password"


def test_hash_token_is_stable_and_not_identity():
    t = new_token()
    assert hash_token(t) == hash_token(t) != t
    assert new_token() != t
