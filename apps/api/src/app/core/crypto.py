from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings
from app.core.errors import AppError


def encrypt(plaintext: str) -> str:
    return Fernet(get_settings().master_key).encrypt(plaintext.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return Fernet(get_settings().master_key).decrypt(token.encode()).decode()
    except InvalidToken:
        raise AppError(
            "vault_key_mismatch", "Stored secrets can't be read with the current master key.", 500
        ) from None
