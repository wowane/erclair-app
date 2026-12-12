"""Admin system page: API configuration, and the workers that reported themselves."""

from datetime import UTC, datetime, timedelta

import pytest

from erclair_api.db import session_scope
from erclair_api.db.models import WorkerInstance


def worker(id: str, seen: timedelta) -> WorkerInstance:
    now = datetime.now(UTC)
    return WorkerInstance(
        id=id,
        version="main-70a31bb",
        config=[{"group": "ingest", "name": "WORKER_POLL_SECONDS", "value": "3"}],
        started_at=now - timedelta(hours=1),
        last_seen_at=now - seen,
    )


def test_closed_to_photographers_and_strangers(app, photographer):
    assert photographer.client.get("/api/admin/system").status_code == 403
    assert app.test_client().get("/api/admin/system").status_code == 401


def test_api_section(admin, monkeypatch):
    monkeypatch.setenv("APP_VERSION", "main-70a31bb")
    r = admin.get("/api/admin/system")
    assert r.status_code == 200
    api = r.json["api"]
    assert api["version"] == "main-70a31bb"
    entries = {e["name"]: e for e in api["config"]}
    assert entries["Alembic"]["value"] == "0002"
    assert entries["API_SFTPGO_DATA_DIR"]["value"] == "/srv/sftpgo/erclair"
    assert entries["API_SFTPGO_SERVICE_PASSWORD"]["value"] is None
    assert entries["API_S3_LIBRARY_BUCKET"]["value"] == "erclair-library"
    assert entries["API_S3_SECRET_ACCESS_KEY"]["value"] is None
    assert "***" in entries["API_DATABASE_URL"]["value"]
    assert r.json["workers"] == []


@pytest.mark.parametrize("seen, online", [(timedelta(seconds=10), True), (timedelta(minutes=10), False)])
def test_workers_report_their_config_and_liveness(admin, seen, online):
    with session_scope() as db:
        db.add(worker("worker-1", seen))
    (w,) = admin.get("/api/admin/system").json["workers"]
    assert w["id"] == "worker-1" and w["version"] == "main-70a31bb"
    assert w["online"] is online
    assert w["config"] == [{"group": "ingest", "name": "WORKER_POLL_SECONDS", "value": "3"}]
