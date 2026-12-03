"""What the worker reports to the system page: never a secret value."""

from erclair_worker.observability import status


def test_redact_url():
    url = "postgresql://erclair:db-pass@postgres:5432/erclair"
    assert status.redact_url(url) == "postgresql://erclair:***@postgres:5432/erclair"
    assert status.redact_url("postgresql://postgres/erclair") == "postgresql://postgres/erclair"
    assert status.redact_url("") == ""


def test_config_entries():
    values = {
        "WORKER_DATABASE_URL": "postgresql://erclair:db-pass@postgres/erclair",
        "WORKER_S3_LIBRARY_BUCKET": "erclair-library",
        "WORKER_S3_ACCESS_KEY_ID": "key-id",
        "WORKER_S3_SECRET_ACCESS_KEY": "",
    }
    entries = {
        e["name"]: e
        for e in status.config_entries(values, env={"WORKER_S3_LIBRARY_BUCKET": "erclair-library"})
    }
    assert "db-pass" not in repr(entries) and "key-id" not in repr(entries)
    assert entries["WORKER_S3_ACCESS_KEY_ID"]["set"] is True
    assert entries["WORKER_S3_SECRET_ACCESS_KEY"]["set"] is False
    assert entries["WORKER_S3_LIBRARY_BUCKET"]["default"] is False
    assert entries["WORKER_S3_REGION"]["default"] is True
    assert entries["Python"]["group"] == "runtime"


def test_exiftool_version(monkeypatch):
    monkeypatch.setattr(status.metadata, "available", lambda: False)
    assert status.exiftool_version() is None
    monkeypatch.setattr(status.metadata, "available", lambda: True)
    monkeypatch.setattr(status.metadata, "EXIFTOOL", "/nonexistent/exiftool")
    assert status.exiftool_version() is None


def test_app_version(monkeypatch):
    monkeypatch.delenv("APP_VERSION", raising=False)
    assert status.app_version() == "dev"
