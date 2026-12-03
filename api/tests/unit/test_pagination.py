"""Keyset pagination: cursors round-trip, bad ones are a 400, pages know whether another follows."""

import uuid
from datetime import UTC, datetime

import pytest

from erclair_api.db.pagination import decode_cursor, encode_cursor, page_limit, split_page
from erclair_api.errors import ApiError

AT = datetime(2026, 11, 17, 10, 0, tzinfo=UTC)


@pytest.mark.parametrize("key, parse", [(42, int), (uuid.uuid4(), uuid.UUID)])
def test_a_cursor_round_trips(key, parse):
    assert decode_cursor(encode_cursor(AT, key), parse) == (AT, key)


@pytest.mark.parametrize(
    "cursor",
    [
        "!!!",
        encode_cursor(datetime(2026, 11, 17, 10, 0), 1),  # no offset: ambiguous
        encode_cursor(AT, "not-a-number"),
    ],
)
def test_a_bad_cursor_is_refused(cursor):
    with pytest.raises(ApiError) as e:
        decode_cursor(cursor, int)
    assert (e.value.status, e.value.code) == (400, "invalid_cursor")


@pytest.mark.parametrize("asked, expected", [(0, 1), (-5, 1), (30, 30), (10_000, 200)])
def test_the_limit_is_clamped(asked, expected):
    assert page_limit(asked, 200) == expected


def test_a_page_knows_whether_more_follows():
    assert split_page([1, 2, 3], 2) == ([1, 2], True)
    assert split_page([1, 2], 2) == ([1, 2], False)
    assert split_page([], 2) == ([], False)
