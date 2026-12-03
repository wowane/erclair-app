"""Pictures the admin uploads for the whole instance (logos, icon, e-mail banner).

Each is stored base64 in `instance_settings` under its own key (not a listed setting) and served to anyone: the
sign-in page and mail clients show them. Only PNG and JPEG get in, checked on their bytes; SVG never does (it can
run scripts on our origin).
"""

import base64
import binascii
import hashlib
from collections.abc import Callable

from sqlalchemy import func, select

from ..accounts.avatar import jpeg_size
from ..db import session_scope
from ..db.models import InstanceSetting
from ..errors import ApiError

_PNG = b"\x89PNG\r\n\x1a\n"


def inspect(data: bytes) -> tuple[str, tuple[int, int] | None] | None:
    """(content type, (width, height)) of a PNG or JPEG; None for anything else."""
    if data[:8] == _PNG and data[12:16] == b"IHDR":
        return "image/png", (int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big"))
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg", jpeg_size(data)
    return None


def decode(
    encoded: str,
    *,
    invalid: Callable[[str], ApiError],
    types: tuple[str, ...],
    max_bytes: int,
    max_px: tuple[int, int],
) -> bytes:
    """The picture's bytes, or the error `invalid` builds from what is wrong with it."""
    try:
        data = base64.b64decode(encoded, validate=True)
    except binascii.Error, ValueError:
        raise invalid("The image is not valid base64.") from None
    if len(data) > max_bytes:
        raise invalid(f"The image is larger than {max_bytes // 1024} KB.")
    kind = inspect(data)
    if kind is None or kind[0] not in types:
        names = " or a ".join(t.removeprefix("image/").upper() for t in types)
        raise invalid(f"The image must be a {names}.")
    size = kind[1]
    if size is None or not 0 < size[0] <= max_px[0] or not 0 < size[1] <= max_px[1]:
        raise invalid(f"The image must be at most {max_px[0]}x{max_px[1]} px.")
    return data


def load(key: str) -> tuple[bytes, str] | None:
    """(bytes, content type), None when nothing usable is stored."""
    with session_scope() as db:
        row = db.get(InstanceSetting, key)
        value = row.value if row else None
    try:
        data = base64.b64decode(value, validate=True) if value else None
    except binascii.Error, ValueError:
        return None
    if data is None or (kind := inspect(data)) is None:
        return None
    return data, kind[0]


def versions(keys: tuple[str, ...]) -> dict[str, str]:
    """A short fingerprint of each stored picture, computed by Postgres: no picture is read to build a page."""
    with session_scope() as db:
        rows = db.execute(
            select(InstanceSetting.key, func.md5(InstanceSetting.value)).where(InstanceSetting.key.in_(keys))
        )
        return {key: digest[:8] for key, digest in rows}


def version(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:8]


def save(key: str, data: bytes) -> None:
    encoded = base64.b64encode(data).decode()
    with session_scope() as db:
        row = db.get(InstanceSetting, key)
        if row is None:
            db.add(InstanceSetting(key=key, value=encoded))
        else:
            row.value = encoded


def delete(key: str) -> None:
    with session_scope() as db:
        row = db.get(InstanceSetting, key)
        if row is not None:
            db.delete(row)
