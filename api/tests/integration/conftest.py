"""Integration tests: the real Flask app and SQL on a real PostgreSQL, migrated with Alembic.

SFTPGo and S3 are in-memory fakes (tests/fakes.py); everything else is production code.

`TEST_DATABASE_URL` names a throwaway database whose name must end in `_test`: it is dropped
and recreated at the start of every session. `make test` sets it to `erclair_test` on the
Compose Postgres. Without a reachable database these tests are skipped locally and fail in CI.
"""

import os
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pytest
from database import recreate_database, run_alembic
from fakes import FakeIngestArea, FakeSFTPGo, FakeStorage, make_config
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import URL, make_url, text
from sqlalchemy.exc import OperationalError

from erclair_api import create_app
from erclair_api.db import session_scope
from erclair_api.db.models import Photo, PhotoFormat, PhotoStatus

ADMIN_LOGIN = "admin"
ADMIN_PASSWORD = "admin-password-for-tests"


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    here = Path(__file__).parent
    for item in items:
        if here in Path(item.fspath).parents:
            item.add_marker(pytest.mark.integration)


def _unavailable(reason: str):
    # In CI a missing database is a broken pipeline, never a silent skip.
    if os.environ.get("CI"):
        pytest.fail(reason, pytrace=False)
    pytest.skip(reason)


# -- database ----------------------------------------------------------------------


@pytest.fixture(scope="session")
def database_url() -> URL:
    """The migrated test database. A URL object, so tracebacks never print the password."""
    raw = os.environ.get("TEST_DATABASE_URL")
    if not raw:
        _unavailable("TEST_DATABASE_URL not set (use `make test-api`)")
    url = make_url(raw)
    try:
        recreate_database(url)
    except ValueError as e:
        pytest.exit(str(e), 2)
    except OperationalError as e:
        _unavailable(f"PostgreSQL not reachable for TEST_DATABASE_URL: {e.orig}")
    run_alembic(url, "upgrade", "head")
    return url


TABLES = (
    "audit_events",
    "instance_settings",
    "invitations",
    "password_resets",
    "signups",
    "email_changes",
    "mail_requests",
    "mfa_challenges",
    "recovery_codes",
    "webauthn_credentials",
    "worker_instances",
    "sessions",
    "import_events",
    "album_archives",
    "photos",
    "albums",
    "users",
)


@pytest.fixture(scope="session")
def app(database_url: URL) -> Flask:
    cfg = make_config(
        database_url=database_url.render_as_string(hide_password=False),
        s3_public_endpoint="https://s3.example.test",
        ftp_public_host="ftp.example.test",
        admin_login=ADMIN_LOGIN,
        admin_email="",
        admin_password=ADMIN_PASSWORD,
        swagger_api_enabled=True,
    )
    app = create_app(cfg)
    app.config["TESTING"] = True
    return app


@pytest.fixture(autouse=True)
def _clean_state(app: Flask) -> Iterator[None]:
    """Each test starts with empty tables and fresh fakes."""
    app.extensions["sftpgo"] = FakeSFTPGo()
    app.extensions["storage"] = FakeStorage()
    app.extensions["ingest_area"] = FakeIngestArea()
    with session_scope() as db:
        db.execute(text(f"TRUNCATE {', '.join(TABLES)} CASCADE"))
    yield


@pytest.fixture
def sftpgo(app: Flask) -> FakeSFTPGo:
    return app.extensions["sftpgo"]


@pytest.fixture
def ingest_area(app: Flask) -> FakeIngestArea:
    return app.extensions["ingest_area"]


@pytest.fixture
def storage(app: Flask) -> FakeStorage:
    return app.extensions["storage"]


# -- actors ------------------------------------------------------------------------


@pytest.fixture
def login(app: Flask) -> Callable[[str, str], FlaskClient]:
    """A new browser (own cookie jar) signed in as `login`."""

    def _login(login: str, password: str) -> FlaskClient:
        client = app.test_client()
        r = client.post("/api/auth/login", json={"login": login, "password": password})
        assert r.status_code == 200, r.json
        return client

    return _login


@pytest.fixture
def admin(app: Flask, login) -> FlaskClient:
    """Admin created by the real bootstrap command (`flask seed`)."""
    result = app.test_cli_runner().invoke(args=["seed"])
    assert result.exit_code == 0, result.output
    return login(ADMIN_LOGIN, ADMIN_PASSWORD)


@dataclass
class Photographer:
    id: uuid.UUID
    name: str
    login: str
    email: str
    ftp_username: str
    web_password: str
    ftp_password: str
    client: FlaskClient  # signed in


@pytest.fixture
def make_photographer(admin: FlaskClient, login) -> Callable[..., Photographer]:
    """Create a photographer through the admin API, like the UI does, and sign them in."""
    counter = iter(range(1, 1000))

    def _make(name: str | None = None, **body) -> Photographer:
        n = next(counter)
        name = name or f"Photographer {n}"
        payload = {
            "name": name,
            "login": f"photo{n}",
            "email": f"p{n}@erclair.test",
            **body,
        }
        r = admin.post("/api/admin/users", json=payload)
        assert r.status_code == 201, r.json
        user, creds = r.json["user"], r.json["credentials"]
        return Photographer(
            id=uuid.UUID(user["id"]),
            name=user["name"],
            login=user["login"],
            email=user["email"],
            ftp_username=user["ftp_username"],
            web_password=creds["web_password"],
            ftp_password=creds["ftp_password"],
            client=login(user["login"], creds["web_password"]),
        )

    return _make


@pytest.fixture
def photographer(make_photographer) -> Photographer:
    return make_photographer("Léa Dupont")


@pytest.fixture
def add_photo() -> Callable[..., Photo]:
    """Insert a photo row the way the worker does (plain insert, server-computed sort_at)."""
    counter = iter(range(1, 100_000))

    def _add(user_id: uuid.UUID, **fields) -> Photo:
        n = next(counter)
        sha = f"{n:064x}"
        fmt = fields.pop("format", PhotoFormat.jpeg)
        ext = "jpg" if fmt == PhotoFormat.jpeg else "arw"
        values = {
            "user_id": user_id,
            "original_name": f"DSC{n:05d}.{ext.upper()}",
            "ftp_path": f"/DCIM/100MSDCF/DSC{n:05d}.{ext.upper()}",
            "s3_key": f"library/{user_id}/originals/{sha[:2]}/{sha}.{ext}",
            "format": fmt,
            "size_bytes": 1000 + n,
            "sha256": sha,
            "status": PhotoStatus.ready,
            "received_at": datetime(2026, 11, 17, 10, 0, tzinfo=UTC),
            **fields,
        }
        with session_scope() as db:
            photo = Photo(**values)
            db.add(photo)
            db.flush()
            db.refresh(photo)  # sort_at is generated by Postgres
        return photo

    return _add
