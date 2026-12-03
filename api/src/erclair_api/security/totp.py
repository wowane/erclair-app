"""Time-based one-time passwords (RFC 6238: HMAC-SHA1, 6 digits, 30 s), as every authenticator app expects."""

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote

PERIOD = 30
DIGITS = 6
WINDOW = 1  # steps accepted on each side of now: clock drift between the phone and the server


def new_secret() -> str:
    """160 random bits, base32 (what the app is given)."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _code(secret: str, step: int) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 10**DIGITS
    return f"{number:0{DIGITS}d}"


def current_step(now: float | None = None) -> int:
    return int((time.time() if now is None else now) // PERIOD)


def matching_step(secret: str, code: str, now: float | None = None) -> int | None:
    """The step `code` is valid for (within the drift window), or None."""
    code = "".join(code.split())
    if len(code) != DIGITS or not (code.isascii() and code.isdigit()):
        return None
    step, found = current_step(now), None
    for candidate in range(step - WINDOW, step + WINDOW + 1):
        if hmac.compare_digest(_code(secret, candidate), code):
            found = candidate  # no early exit: the time taken does not say which step matched
    return found


def uri(secret: str, account: str, issuer: str = "erclair") -> str:
    """The otpauth:// link a QR code carries."""
    label = f"{quote(issuer, safe='')}:{quote(account, safe='')}"
    return f"otpauth://totp/{label}?secret={secret}&issuer={quote(issuer, safe='')}&algorithm=SHA1&digits={DIGITS}&period={PERIOD}"
