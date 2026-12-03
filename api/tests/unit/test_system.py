"""System page: configuration entries never carry a secret value."""

from fakes import make_config

from erclair_api.instance import system


def entries(**overrides):
    cfg = make_config(
        database_url="postgresql+psycopg://erclair:db-pass@postgres:5432/erclair",
        secret_key="session-signing-secret",
        sftpgo_admin_password="sftpgo-pass",
        sftpgo_service_password="service-secret",
        s3_access_key_id="access-key-id",
        s3_secret_access_key="s3-secret",
        admin_password="",
        **overrides,
    )
    return {
        e["name"]: e for e in system.config_entries(cfg, env={"API_S3_LIBRARY_BUCKET": "erclair-library"})
    }


def test_secret_values_never_appear():
    shown = entries()
    dumped = repr(shown)
    for secret in (
        "db-pass",
        "session-signing-secret",
        "sftpgo-pass",
        "access-key-id",
        "s3-secret",
        "service-secret",
    ):
        assert secret not in dumped
    assert shown["API_SECRET_KEY"] == {
        "group": "auth",
        "name": "API_SECRET_KEY",
        "value": None,
        "secret": True,
        "set": True,
        "default": True,
    }
    assert shown["API_ADMIN_PASSWORD"]["set"] is False


def test_database_url_is_shown_without_its_password():
    assert entries()["API_DATABASE_URL"]["value"] == "postgresql+psycopg://erclair:***@postgres:5432/erclair"
    assert system.redact_url("") == ""


def test_plain_values_and_defaults():
    shown = entries(cookie_secure=True)
    assert shown["API_COOKIE_SECURE"]["value"] == "true"
    assert shown["API_FTP_PUBLIC_PORT"]["value"] == "2121"
    assert shown["API_S3_LIBRARY_BUCKET"]["default"] is False  # set in the environment
    assert shown["API_S3_REGION"]["default"] is True  # code default
    assert shown["API_S3_REGION"]["set"] is None  # only meaningful for secrets


def test_app_version(monkeypatch):
    monkeypatch.delenv("APP_VERSION", raising=False)
    assert system.app_version() == "dev"
    monkeypatch.setenv("APP_VERSION", "main-70a31bb")
    assert system.app_version() == "main-70a31bb"
