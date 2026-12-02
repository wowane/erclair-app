"""Keyset pagination shared by the galleries and the import log.

A page is ordered newest first on `(time, key)`; its cursor is the position of the last row served:
opaque to the client (urlsafe base64 of `<iso time>|<key>`), a malformed one is a 400.
"""

import base64
from collections.abc import Callable, Sequence
from datetime import datetime

from sqlalchemy import ColumnElement, or_

from ..errors import ApiError


def page_limit(limit: int, maximum: int) -> int:
    """`limit` clamped to `1..maximum`."""
    return max(1, min(limit, maximum))


def encode_cursor(at: datetime, key: object) -> str:
    raw = f"{at.isoformat()}|{key}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor[K](cursor: str, key_type: Callable[[str], K]) -> tuple[datetime, K]:
    """The `(time, key)` position of a cursor; `key_type` parses the key (`int`, `uuid.UUID`)."""
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        at, _, key = raw.partition("|")
        position = datetime.fromisoformat(at), key_type(key)
    except ValueError:
        raise ApiError(400, "invalid_cursor", "Invalid pagination cursor.") from None
    if position[0].tzinfo is None:
        raise ApiError(400, "invalid_cursor", "Invalid pagination cursor.")
    return position


def older_than(time_column, key_column, at: datetime, key) -> ColumnElement[bool]:
    """Rows strictly after the position `(at, key)` in `(time DESC, key DESC)` order."""
    return or_(time_column < at, (time_column == at) & (key_column < key))


def split_page[T](rows: Sequence[T], limit: int) -> tuple[list[T], bool]:
    """Rows fetched with `LIMIT limit + 1`: the page, and whether there is a next one."""
    return list(rows[:limit]), len(rows) > limit
