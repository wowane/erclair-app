"""Profile photos: one small JPEG per user, cropped and resized by the browser.

The browser sends a square JPEG (canvas output: no metadata). The API only checks that it is a
JPEG of a sane size, stores it under a content-addressed key and forgets the previous one.
"""

import base64
import binascii
import hashlib

from ..db import session_scope
from ..db.models import User
from ..errors import ApiError
from ..serializers import serialize_user
from ..services import storage

MAX_BYTES = 512 * 1024
MAX_PX = 1024
# Start-of-frame markers carry the image size (C4, C8 and CC share the range but are not frames).
_SOF = set(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}


def jpeg_size(data: bytes) -> tuple[int, int] | None:
    """(width, height) read from the JPEG's frame header, None when `data` is not a JPEG."""
    if data[:3] != b"\xff\xd8\xff":
        return None
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            return None
        marker = data[i + 1]
        if marker == 0xFF:  # fill byte
            i += 1
            continue
        if marker in _SOF:
            return int.from_bytes(data[i + 7 : i + 9], "big"), int.from_bytes(data[i + 5 : i + 7], "big")
        if marker == 0xDA:  # scan data starts: no frame header found
            return None
        i += 2 + int.from_bytes(data[i + 2 : i + 4], "big")
    return None


def _invalid(message: str) -> ApiError:
    return ApiError(400, "invalid_avatar", message, field="image")


def set_avatar(user: User, encoded: str) -> dict:
    try:
        data = base64.b64decode(encoded, validate=True)
    except binascii.Error, ValueError:
        raise _invalid("The image is not valid base64.") from None
    if len(data) > MAX_BYTES:
        raise _invalid("The image is too large.")
    size = jpeg_size(data)
    if size is None:
        raise _invalid("The image must be a JPEG.")
    if not 0 < size[0] <= MAX_PX or not 0 < size[1] <= MAX_PX:
        raise _invalid(f"The image must be at most {MAX_PX} px on each side.")

    key = f"library/{user.id}/avatar/{hashlib.sha256(data).hexdigest()[:32]}.jpg"
    old = user.avatar_key
    if key != old:
        storage().put(key, data, "image/jpeg")
    with session_scope() as db:
        row = db.get_one(User, user.id)
        row.avatar_key = key
        db.flush()
        db.refresh(row)
        view = serialize_user(row)
    if old and old != key:
        storage().delete_keys([old])
    return view


def remove_avatar(user: User) -> dict:
    with session_scope() as db:
        row = db.get_one(User, user.id)
        old, row.avatar_key = row.avatar_key, None
        db.flush()
        db.refresh(row)
        view = serialize_user(row)
    if old:
        storage().delete_keys([old])
    return view
