import base64
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from erclair_api.errors import ApiError
from erclair_api.library.albums import decode_cursor, encode_cursor


def test_cursor_round_trip():
    photo = SimpleNamespace(sort_at=datetime(2026, 11, 17, 10, 0, 0, 123000, tzinfo=UTC), id=uuid.uuid4())
    cursor = encode_cursor(photo)
    assert "=" not in cursor  # URL friendly
    assert decode_cursor(cursor) == (photo.sort_at, photo.id)


def _b64(raw: str) -> str:
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


@pytest.mark.parametrize(
    "cursor",
    [
        "",
        "nope",
        _b64("2026-11-17|not-a-uuid"),
        _b64(f"2026-11-17T10:00:00|{uuid.uuid4()}"),  # naive time: ambiguous position
        "%%%",
    ],
)
def test_bad_cursor_is_a_400(cursor):
    with pytest.raises(ApiError) as e:
        decode_cursor(cursor)
    assert e.value.status == 400 and e.value.code == "invalid_cursor"
