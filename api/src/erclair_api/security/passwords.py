import hashlib
import secrets

from werkzeug.security import check_password_hash, generate_password_hash

# Lowercase + digits without look-alikes (0/o, 1/l/i): easy to type on a camera keypad.
_CAMERA_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"
_WEB_ALPHABET = _CAMERA_ALPHABET + "ABCDEFGHJKLMNPQRSTUVWXYZ"


def hash_password(password: str) -> str:
    return generate_password_hash(password, method="scrypt")


def verify_password(password_hash: str, password: str) -> bool:
    return check_password_hash(password_hash, password)


# Checked in place of an unknown account's hash, so a wrong login or album costs as much as a wrong password.
DUMMY_HASH = hash_password("not-a-real-password")


FTP_PASSWORD_LENGTH = 16


def generate_ftp_password(length: int = FTP_PASSWORD_LENGTH) -> str:
    return "".join(secrets.choice(_CAMERA_ALPHABET) for _ in range(length))


def looks_like_ftp_password(password: str) -> bool:
    """True for anything the FTP password generator could produce.

    The FTP password is never the web password: generated web passwords are shorter, and a password chosen
    by a person may not have this shape, so the two can never collide (the FTP secret is only stored hashed
    by SFTPGo, so it cannot be compared directly)."""
    return len(password) == FTP_PASSWORD_LENGTH and all(c in _CAMERA_ALPHABET for c in password)


def generate_web_password(length: int = 14) -> str:
    return "".join(secrets.choice(_WEB_ALPHABET) for _ in range(length))


def new_session_token() -> tuple[str, str]:
    """Return (token for the cookie, id stored in DB)."""
    token = secrets.token_urlsafe(32)
    return token, hashlib.sha256(token.encode()).hexdigest()


def session_id_from_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
