import re

from erclair_api.security.passwords import (
    generate_ftp_password,
    generate_web_password,
    hash_password,
    looks_like_ftp_password,
    new_session_token,
    session_id_from_token,
    verify_password,
)

LOOK_ALIKES = set("01ilo") | set("IO")


def test_password_hash_roundtrip():
    h = hash_password("correct horse battery")
    assert h.startswith("scrypt:")
    assert verify_password(h, "correct horse battery")
    assert not verify_password(h, "wrong")
    assert hash_password("correct horse battery") != h  # salted


def test_web_passwords_never_look_like_ftp_passwords():
    """The two are never the same secret: generated ones differ in length, chosen ones are refused."""
    assert not any(looks_like_ftp_password(generate_web_password()) for _ in range(200))
    assert looks_like_ftp_password(generate_ftp_password())
    assert not looks_like_ftp_password("a-long-enough-password")
    assert not looks_like_ftp_password(generate_ftp_password() + "x")


def test_ftp_password_is_camera_friendly():
    # Many samples, so a look-alike in the alphabet would show up.
    sample = "".join(generate_ftp_password() for _ in range(200))
    assert all(len(generate_ftp_password()) == 16 for _ in range(5))
    assert re.fullmatch(r"[a-z2-9]+", sample)
    assert not set(sample) & LOOK_ALIKES


def test_web_password_mixes_case_without_look_alikes():
    sample = "".join(generate_web_password() for _ in range(200))
    assert len(generate_web_password()) == 14
    assert re.fullmatch(r"[a-zA-Z2-9]+", sample)
    assert not set(sample) & LOOK_ALIKES
    assert re.search(r"[A-Z]", sample) and re.search(r"[a-z]", sample)


def test_session_token_is_hashed_at_rest():
    token, sid = new_session_token()
    assert sid != token and len(sid) == 64
    assert session_id_from_token(token) == sid
    assert new_session_token()[0] != token
