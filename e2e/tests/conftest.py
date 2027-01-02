"""End-to-end tests against a running stack (`make e2e` starts its own instance of the apps, scripts/e2e.sh).

Every test creates its own photographers with unique names and deletes them afterwards, so the
suite can run against a dev stack without touching existing data.

Env (`make e2e` passes the API's file, api/.env, and the library bucket of its instance): API_ADMIN_LOGIN, API_ADMIN_PASSWORD,
E2E_WEB_URL (default http://localhost:3001), API_FTP_PUBLIC_HOST / API_FTP_PUBLIC_PORT, API_S3_PUBLIC_ENDPOINT,
API_S3_REGION, API_S3_ACCESS_KEY_ID, API_S3_SECRET_ACCESS_KEY, API_SFTPGO_URL, API_SFTPGO_SERVICE_PASSWORD,
E2E_SFTPGO_SERVICE_USER, E2E_S3_LIBRARY_BUCKET, E2E_MAILPIT_URL (default http://localhost:8025); for the expiry only,
which `make e2e` alone sets since it deletes for good: E2E_LIBRARY_EXPIRED_TOKEN, E2E_DATABASE, E2E_DATABASE_USER.
"""

import os
import subprocess
import uuid
from collections.abc import Callable, Iterator

import boto3
import pytest
import requests
from botocore.config import Config as BotoConfig
from playwright.sync_api import expect
from stack import ROOT, WEB_URL, Api, Credentials, IngestArea, Photographer, wait_for

STARTUP_TIMEOUT = float(os.environ.get("E2E_STARTUP_TIMEOUT", "240"))

# Several browsers run at once (make e2e) on a machine that also builds and hashes passwords (scrypt): give
# assertions 10 s instead of 5 before they fail. They still pass as soon as the page is right.
expect.set_options(timeout=10_000)


def _env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        pytest.exit(f"{name} is not set: run the suite through `make e2e`", 2)
    return value


@pytest.fixture(scope="session", autouse=True)
def stack_ready() -> None:
    """The web app answers and the API behind its rewrite is healthy (Postgres, SFTPGo and S3 up)."""

    def healthy():
        try:
            api = requests.get(f"{WEB_URL}/api/health", timeout=5)
            login = requests.get(f"{WEB_URL}/login", timeout=5)
        except requests.RequestException:
            return False
        if not (api.ok and login.ok):
            return False
        health = api.json()
        return (
            health.get("sftpgo") is True
            and health.get("ingest") == "ok"
            and health.get("s3") == {"library": "ok"}
        )

    wait_for(healthy, f"the stack at {WEB_URL} (run the suite with `make e2e`)", STARTUP_TIMEOUT, 2)


@pytest.fixture(scope="session")
def base_url() -> str:
    """Base URL of every Playwright page (overrides pytest-base-url)."""
    return WEB_URL


@pytest.fixture(scope="session")
def admin_credentials() -> Credentials:
    return Credentials(_env("API_ADMIN_LOGIN"), _env("API_ADMIN_PASSWORD"))


@pytest.fixture(scope="session")
def admin(admin_credentials) -> Api:
    try:
        return Api.login(admin_credentials)
    except AssertionError as e:
        pytest.exit(f"{e}. ADMIN_* in .env must match the admin of the running stack.", 2)


@pytest.fixture
def cleanup(admin: Api) -> Iterator[Callable[[str], None]]:
    """Register a user id created by a test; it is deleted (FTP account, files, rows) at teardown."""
    ids: list[str] = []
    yield ids.append
    for user_id in ids:
        r = admin.delete(f"/admin/users/{user_id}")
        assert r.status_code in (200, 404), r.text


@pytest.fixture
def make_photographer(admin: Api, cleanup) -> Callable[..., Photographer]:
    def _make(name: str = "Léa Dupont") -> Photographer:
        tag = uuid.uuid4().hex[:8]
        created = admin.json_call(
            "POST",
            "/admin/users",
            {
                "name": f"{name} {tag}",
                "login": f"e2e-{tag}",
                "email": f"e2e-{tag}@erclair.test",
            },
            expect=201,
        )
        user, creds = created["user"], created["credentials"]
        cleanup(user["id"])
        return Photographer(
            id=user["id"],
            name=user["name"],
            login=user["login"],
            ftp_username=user["ftp_username"],
            web_password=creds["web_password"],
            ftp_password=creds["ftp_password"],
            api=Api.login(Credentials(user["login"], creds["web_password"])),
        )

    return _make


@pytest.fixture
def photographer(make_photographer) -> Photographer:
    return make_photographer()


@pytest.fixture(scope="session")
def s3():
    """The library's S3, with the API's keys."""
    return boto3.client(
        "s3",
        endpoint_url=os.environ.get("API_S3_PUBLIC_ENDPOINT", "http://localhost:8333"),
        region_name=os.environ.get("API_S3_REGION", "us-east-1"),
        aws_access_key_id=_env("API_S3_ACCESS_KEY_ID"),
        aws_secret_access_key=_env("API_S3_SECRET_ACCESS_KEY"),
        config=BotoConfig(s3={"addressing_style": "path"}),
    )


@pytest.fixture(scope="session")
def sftpgo_url() -> str:
    return os.environ.get("API_SFTPGO_URL") or "http://localhost:8080"


@pytest.fixture(scope="session")
def service_credentials() -> Credentials:
    return Credentials(_env("E2E_SFTPGO_SERVICE_USER"), _env("API_SFTPGO_SERVICE_PASSWORD"))


@pytest.fixture(scope="session")
def ingest_area(sftpgo_url, service_credentials) -> IngestArea:
    """What cameras upload (and where the worker quarantines), as this instance's apps see it."""
    return IngestArea(sftpgo_url, service_credentials)


@pytest.fixture(scope="session")
def expired_token() -> str:
    """What the scheduled job sends (API_LIBRARY_EXPIRED_TOKEN of this instance)."""
    return _env("E2E_LIBRARY_EXPIRED_TOKEN")


@pytest.fixture(scope="session")
def age() -> Callable[[str, int], None]:
    """Make everything a photographer has older by some days: only the database can, no API does."""
    database, user = _env("E2E_DATABASE"), _env("E2E_DATABASE_USER")
    assert database.endswith("_e2e"), "never on a database that holds real photos"
    psql = ["docker", "compose", "exec", "-T", "postgres", "psql", "-qU", user, "-d", database]

    def _age(user_id: str, days: int) -> None:
        sql = "".join(
            f"UPDATE {table} SET created_at = created_at - make_interval(days => :days) WHERE user_id = :'id';"
            for table in ("photos", "albums")
        )
        options = ["-v", "ON_ERROR_STOP=1", "-v", f"days={days}", "-v", f"id={user_id}"]
        subprocess.run([*psql, *options], input=sql, text=True, check=True, cwd=ROOT, timeout=30)

    return _age


@pytest.fixture(scope="session")
def library_bucket() -> str:
    """What the app serves."""
    return _env("E2E_S3_LIBRARY_BUCKET")
