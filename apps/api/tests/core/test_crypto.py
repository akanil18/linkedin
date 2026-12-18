import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.crypto import decrypt, encrypt
from app.core.errors import AppError


def test_encrypt_round_trip():
    token = encrypt("sk-abc")
    assert token != "sk-abc"
    assert decrypt(token) == "sk-abc"


def test_wrong_master_key_raises_vault_key_mismatch(monkeypatch):
    token = encrypt("sk-abc")
    monkeypatch.setattr(get_settings(), "master_key", Fernet.generate_key().decode())
    with pytest.raises(AppError) as e:
        decrypt(token)
    assert e.value.code == "vault_key_mismatch" and e.value.status == 500


def test_settings_reject_invalid_master_key(monkeypatch):
    monkeypatch.setenv("MASTER_KEY", "not-a-key")
    with pytest.raises(ValidationError):
        Settings()
