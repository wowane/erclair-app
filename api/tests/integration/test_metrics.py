"""Prometheus metrics: request instrumentation and the business gauges read from Postgres."""

import socket
import urllib.request
from dataclasses import replace

from flask import Flask
from prometheus_client import REGISTRY

from erclair_api.db.models import PhotoStatus
from erclair_api.observability import metrics, telemetry
from erclair_api.observability.metrics import BusinessCollector


def sample(name: str, **labels) -> float:
    return REGISTRY.get_sample_value(name, labels) or 0.0


def families(database_url, ttl: float = 0) -> dict[str, list]:
    """A fresh collector (no cache): metric name -> samples."""
    collector = BusinessCollector(database_url.render_as_string(hide_password=False), ttl=ttl)
    try:
        return {m.name: m.samples for m in collector.collect()}
    finally:
        collector.close()


def by_labels(samples) -> dict[tuple, float]:
    return {tuple(s.labels.values()): s.value for s in samples}


def test_requests_are_counted_by_route_template(photographer):
    labels = {"method": "GET", "route": "/api/photos/<uuid:photo_id>/thumb", "status": "404"}
    before = sample("erclair_api_http_requests_total", **labels)
    photographer.client.get("/api/photos/00000000-0000-0000-0000-000000000000/thumb")
    assert sample("erclair_api_http_requests_total", **labels) == before + 1
    assert sample("erclair_api_http_requests_in_progress") == 0  # nothing leaks after a request


def test_unknown_paths_share_one_label(app):
    labels = {"method": "GET", "route": "unmatched", "status": "404"}
    before = sample("erclair_api_http_requests_total", **labels)
    app.test_client().get("/api/does-not-exist-1")
    app.test_client().get("/api/does-not-exist-2")
    assert sample("erclair_api_http_requests_total", **labels) == before + 2


def test_logins_and_error_codes(app, photographer):
    ok = sample("erclair_api_logins_total", result="success")
    bad = sample("erclair_api_logins_total", result="invalid")
    err = sample("erclair_api_errors_total", code="invalid_credentials")
    r = app.test_client().post("/api/auth/login", json={"login": photographer.login, "password": "nope"})
    assert r.status_code == 401
    assert sample("erclair_api_logins_total", result="invalid") == bad + 1
    assert sample("erclair_api_errors_total", code="invalid_credentials") == err + 1
    app.test_client().post(
        "/api/auth/login", json={"login": photographer.login, "password": photographer.web_password}
    )
    assert sample("erclair_api_logins_total", result="success") == ok + 1


def test_sql_is_measured(admin):
    assert sample("erclair_api_db_query_duration_seconds_count") > 0
    assert (
        sample("erclair_api_http_request_duration_seconds_count", method="POST", route="/api/auth/login") > 0
    )


def test_business_gauges(database_url, photographer, add_photo):
    add_photo(photographer.id, size_bytes=1000)
    add_photo(photographer.id, size_bytes=500, status=PhotoStatus.processing)
    m = families(database_url)

    assert by_labels(m["erclair_business_db_up"])[()] == 1
    assert by_labels(m["erclair_users"])[("photographer", "active")] == 1
    photos = by_labels(m["erclair_photos"])
    assert photos[("ready", "jpeg")] == 1
    assert photos[("processing", "jpeg")] == 1
    assert by_labels(m["erclair_photos_stored_bytes"])[("jpeg",)] == 1500
    assert m["erclair_photos_oldest_processing_age_seconds"][0].value >= 0
    assert by_labels(m["erclair_sessions_active"])[()] >= 1
    assert by_labels(m["erclair_workers_registered"])[("online",)] == 0
    assert by_labels(m["erclair_build_info"])


def test_business_gauges_are_cached(database_url, photographer, add_photo):
    collector = BusinessCollector(database_url.render_as_string(hide_password=False), ttl=60)
    first = {m.name: m.samples for m in collector.collect()}
    add_photo(photographer.id)
    second = {m.name: m.samples for m in collector.collect()}
    collector.close()
    assert first["erclair_photos"] == second["erclair_photos"]  # no query within the TTL


def test_business_gauges_degrade_when_the_database_is_down():
    collector = BusinessCollector("postgresql+psycopg://nobody:x@127.0.0.1:1/none", ttl=0)
    out = {m.name: m.samples for m in collector.collect()}
    collector.close()
    assert out["erclair_business_db_up"][0].value == 0
    assert "erclair_photos" not in out  # the other series are still served, just not these


def test_metrics_server_merges_worker_processes(database_url, tmp_path, monkeypatch):
    """What gunicorn's master serves: the multiprocess directory plus the business gauges."""
    monkeypatch.setenv("PROMETHEUS_MULTIPROC_DIR", str(tmp_path))
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = metrics.serve(port, database_url.render_as_string(hide_password=False))
    try:
        body = urllib.request.urlopen(f"http://127.0.0.1:{port}/metrics", timeout=5).read().decode()
    finally:
        server.shutdown()
        server.server_close()
    assert "erclair_build_info" in body
    assert "erclair_business_db_up 1.0" in body


def test_tracing_is_off_without_an_endpoint(app):
    assert telemetry.init_tracing(Flask("t"), app.config["CFG"]) is False


def test_tracing_turns_on_with_an_endpoint(app):
    from opentelemetry.instrumentation.botocore import BotocoreInstrumentor
    from opentelemetry.instrumentation.requests import RequestsInstrumentor
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor

    cfg = replace(app.config["CFG"], otlp_endpoint="http://127.0.0.1:1")
    try:
        assert telemetry.init_tracing(Flask("t"), cfg) is True
    finally:
        for instrumentor in (SQLAlchemyInstrumentor, RequestsInstrumentor, BotocoreInstrumentor):
            instrumentor().uninstrument()


def test_audit_events_are_counted_by_action_and_outcome(admin, photographer):
    labels = {"action": "mfa.reset", "outcome": "success"}
    before = sample("erclair_api_audit_events_total", **labels)
    admin.delete(f"/api/admin/users/{photographer.id}/mfa")
    assert sample("erclair_api_audit_events_total", **labels) == before + 1
