"""A minimal CBOR (RFC 8949) reader: what WebAuthn needs to read an attestation and a COSE key.

Definite lengths only (CTAP2 canonical form). Supports integers, byte and text strings, arrays, maps,
booleans and null. Anything else (tags, floats, indefinite lengths) is refused.
"""

MAX_DEPTH = 8


class CborError(ValueError):
    pass


def loads(data: bytes) -> object:
    value, end = decode(data)
    if end != len(data):
        raise CborError("trailing bytes")
    return value


def decode(data: bytes, offset: int = 0, depth: int = 0) -> tuple[object, int]:
    """(value, offset after it)."""
    if depth > MAX_DEPTH:
        raise CborError("too deep")
    try:
        initial = data[offset]
    except IndexError:
        raise CborError("truncated") from None
    major, info = initial >> 5, initial & 0x1F
    offset += 1
    if major == 7:
        if info in (20, 21):
            return info == 21, offset
        if info == 22:
            return None, offset
        raise CborError("unsupported simple value")
    if info < 24:
        arg = info
    elif info in (24, 25, 26, 27):
        size = 1 << (info - 24)
        if offset + size > len(data):
            raise CborError("truncated")
        arg = int.from_bytes(data[offset : offset + size], "big")
        offset += size
    else:
        raise CborError("unsupported length")
    if major == 0:
        return arg, offset
    if major == 1:
        return -1 - arg, offset
    if major in (2, 3):
        if offset + arg > len(data):
            raise CborError("truncated")
        raw = data[offset : offset + arg]
        offset += arg
        if major == 2:
            return bytes(raw), offset
        try:
            return raw.decode(), offset
        except UnicodeDecodeError:
            raise CborError("invalid text") from None
    if major == 4:
        if arg > len(data):
            raise CborError("truncated")
        items = []
        for _ in range(arg):
            item, offset = decode(data, offset, depth + 1)
            items.append(item)
        return items, offset
    if major == 5:
        if arg > len(data):
            raise CborError("truncated")
        out: dict = {}
        for _ in range(arg):
            key, offset = decode(data, offset, depth + 1)
            value, offset = decode(data, offset, depth + 1)
            if not isinstance(key, (int, str)):
                raise CborError("unsupported map key")
            out[key] = value
        return out, offset
    raise CborError("unsupported type")
