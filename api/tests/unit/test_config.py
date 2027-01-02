"""Settings read from the environment: the ones that decide what gets deleted."""

import pytest

from erclair_api.config import Config

DAYS, TOKEN = "API_LIBRARY_EXPIRY_DAYS", "API_LIBRARY_EXPIRED_TOKEN"


@pytest.fixture(autouse=True)
def environment(monkeypatch):
    for name in (
        "API_DATABASE_URL",
        "API_SFTPGO_ADMIN_USER",
        "API_SFTPGO_ADMIN_PASSWORD",
        "API_SFTPGO_SERVICE_PASSWORD",
        "API_S3_ACCESS_KEY_ID",
        "API_S3_SECRET_ACCESS_KEY",
    ):
        monkeypatch.setenv(name, "x")
    for name in (DAYS, TOKEN):
        monkeypatch.setenv(name, "")


def test_the_expiry_of_the_library_is_off_unless_configured(monkeypatch):
    cfg = Config.from_env()
    assert (cfg.library_expiry_days, cfg.library_expired_token) == (0, "")
    monkeypatch.setenv(DAYS, "7")
    monkeypatch.setenv(TOKEN, "t" * 32 + "\n")  # as a file mounted from a Secret ends
    cfg = Config.from_env()
    assert (cfg.library_expiry_days, cfg.library_expired_token) == (7, "t" * 32)


@pytest.mark.parametrize("days", ["7d", "-1", "1.5", "36501", "9999999", "week"])
def test_a_doubtful_number_of_days_stops_the_start(monkeypatch, days):
    monkeypatch.setenv(DAYS, days)
    with pytest.raises(RuntimeError, match=DAYS):
        Config.from_env()


@pytest.mark.parametrize("token", ["a" * 31, "a" * 20 + "=" + "b" * 20, "é" * 40, "two words " * 4])
def test_a_token_no_request_could_send_stops_the_start(monkeypatch, token):
    monkeypatch.setenv(TOKEN, token)
    with pytest.raises(RuntimeError, match=TOKEN) as refused:
        Config.from_env()
    assert token not in str(refused.value)


def test_a_base64_token_is_accepted(monkeypatch):
    token = "ab+/" * 10 + "abc="
    monkeypatch.setenv(TOKEN, token)
    assert Config.from_env().library_expired_token == token
