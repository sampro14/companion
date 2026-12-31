import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr


def _fernet(secret_key: SecretStr) -> Fernet:
    # A label keeps this key separate from other uses of the same secret.
    digest = hashlib.sha256(b"stored-tokens:" + secret_key.get_secret_value().encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt(value: str, secret_key: SecretStr) -> str:
    return _fernet(secret_key).encrypt(value.encode()).decode()


def decrypt(value: str, secret_key: SecretStr) -> str | None:
    """Return None if the value was encrypted with a different key."""
    try:
        return _fernet(secret_key).decrypt(value.encode()).decode()
    except InvalidToken:
        return None
