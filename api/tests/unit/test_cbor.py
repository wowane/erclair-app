import pytest
from authenticator import cbor as encode

from erclair_api.security import cbor


def test_round_trips_what_a_security_key_sends():
    value = {
        "fmt": "none",
        "attStmt": {},
        "authData": b"\x00\x01" * 40,
        1: 2,
        -1: [1, -5, 300, 70000, True, False],
    }
    assert cbor.loads(encode(value)) == value


def test_decode_reports_where_the_value_ends():
    data = encode({1: 2}) + b"rest"
    value, end = cbor.decode(data)
    assert value == {1: 2} and data[end:] == b"rest"


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"\x18",
        b"\x42a",
        b"\x5f",
        b"\xc1\x01",
        b"\xfb" + bytes(8),
        b"\xa1\x80\x01",
        b"\x01\x02",
        b"\x61\xff",
    ],
    ids=[
        "empty",
        "short-int",
        "short-bytes",
        "indefinite",
        "tag",
        "float",
        "array-key",
        "trailing",
        "bad-utf8",
    ],
)
def test_refuses_what_it_does_not_understand(data):
    with pytest.raises(cbor.CborError):
        cbor.loads(data)


def test_refuses_deep_nesting():
    with pytest.raises(cbor.CborError):
        cbor.loads(b"\x81" * 20 + b"\x01")


def test_a_huge_declared_length_does_not_allocate():
    with pytest.raises(cbor.CborError):
        cbor.loads(b"\x9b" + (2**60).to_bytes(8, "big"))
