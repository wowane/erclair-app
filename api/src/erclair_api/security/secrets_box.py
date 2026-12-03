"""Encryption at rest for secret instance settings (SMTP password, mail API key) and authenticator secrets (TOTP).

The key is derived from `API_SECRET_KEY` (HKDF), so a database dump alone does not reveal them.
Changing `API_SECRET_KEY` makes the saved secrets unreadable: they count as unset and must be entered
again (a variable set in the environment keeps working, it is never stored).
"""

import base64

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

SETTINGS = b"erclair instance settings"


def _fernet(secret_key: str, purpose: bytes) -> Fernet:
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=purpose).derive(secret_key.encode())
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(plain: str, secret_key: str, purpose: bytes = SETTINGS) -> str:
    """`purpose` gives each use its own key: a value encrypted for one cannot be read as another."""
    return _fernet(secret_key, purpose).encrypt(plain.encode()).decode()


def decrypt(token: str, secret_key: str, purpose: bytes = SETTINGS) -> str | None:
    """The plain text, or None when the token was made with another key or is damaged."""
    try:
        return _fernet(secret_key, purpose).decrypt(token.encode()).decode()
    except InvalidToken, ValueError:
        return None
