"""Prometheus metrics and tracing of the worker: what an ingest pass leaves on /metrics."""

import socket
import urllib.request
from datetime import UTC, datetime, timedelta

import pytest
from prometheus_client import REGISTRY
from support import LIBRARY_BUCKET, FakeDB, FakeS3, FakeSFTPGo, camera_jpeg, ingest_area

from erclair_worker.ingest import Worker
from erclair_worker.observability import metrics, telemetry
from erclair_worker.settings import Settings

SETTLED = (datetime.now(UTC) - timedelta(minutes=1)).replace(microsecond=0)


def sample(name: str, **labels) -> float:
    return REGISTRY.get_sample_value(name, labels) or 0.0


@pytest.fixture
def s3() -> FakeS3:
    return FakeS3()


@pytest.fixture
def sftpgo() -> FakeSFTPGo:
    return FakeSFTPGo()


@pytest.fixture
def db() -> FakeDB:
    return FakeDB({"ana": ("u-ana", None, None, None), "ben": ("u-ben", 1024, 1024 * 1024, None)})


@pytest.fixture
def worker(s3, sftpgo, db) -> Worker:
    settings = Settings(database_url="", library_bucket=LIBRARY_BUCKET, settle_seconds=2)
    return Worker(settings, s3, ingest_area(sftpgo), db)


def test_stored_photo_is_counted_and_timed(worker, s3, sftpgo):
    stored = sample("erclair_worker_files_total", outcome="stored", reason="")
    ready = sample("erclair_worker_derive_total", format="jpeg", result="ready")
    latency = sample("erclair_worker_upload_to_ready_seconds_count")
    photo = camera_jpeg(800, 600)
    sftpgo.upload("ingest/ana/DSC1.JPG", photo, SETTLED)
    worker.scan()
    assert sample("erclair_worker_files_total", outcome="stored", reason="") == stored + 1
    assert sample("erclair_worker_derive_total", format="jpeg", result="ready") == ready + 1
    assert sample("erclair_worker_upload_to_ready_seconds_count") == latency + 1
    assert sample("erclair_worker_stored_bytes_total", format="jpeg") >= len(photo)
    assert sample("erclair_worker_ingest_pending_files") == 0


def test_duplicates_and_rejections_have_their_own_series(worker, s3, sftpgo):
    dup = sample("erclair_worker_files_total", outcome="duplicate", reason="")
    bad = sample("erclair_worker_files_total", outcome="rejected", reason="mismatch")
    unsupported = sample("erclair_worker_files_total", outcome="rejected", reason="unsupported")
    incomplete = sample("erclair_worker_files_total", outcome="rejected", reason="incomplete")
    unknown = sample("erclair_worker_files_total", outcome="unknown_user", reason="")
    photo = camera_jpeg(800, 600)
    sftpgo.upload("ingest/ana/A.JPG", photo, SETTLED)
    sftpgo.upload("ingest/ana/B.JPG", photo, SETTLED)
    sftpgo.upload("ingest/ana/C.JPG", b"not a jpeg at all", SETTLED)
    sftpgo.upload("ingest/ana/D.TXT", b"hello", SETTLED)
    sftpgo.upload("ingest/ghost/E.JPG", photo, SETTLED)
    sftpgo.upload("ingest/ana/.sftpgo-upload.abc.F.JPG", photo[:5000], SETTLED - timedelta(days=2))
    worker.scan()
    assert sample("erclair_worker_files_total", outcome="duplicate", reason="") == dup + 1
    assert sample("erclair_worker_files_total", outcome="rejected", reason="mismatch") == bad + 1
    assert sample("erclair_worker_files_total", outcome="rejected", reason="unsupported") == unsupported + 1
    assert sample("erclair_worker_files_total", outcome="rejected", reason="incomplete") == incomplete + 1
    assert sample("erclair_worker_files_total", outcome="unknown_user", reason="") == unknown + 1


def test_excluded_formats_and_fitted_jpegs(s3, sftpgo, db):
    excluded = sample("erclair_worker_files_total", outcome="rejected", reason="excluded")
    fitted = sample("erclair_worker_jpeg_fit_total", result="fitted")
    from erclair_worker.media.formats import parse_import_extensions

    worker = Worker(
        Settings(
            database_url="",
            library_bucket=LIBRARY_BUCKET,
            import_extensions=parse_import_extensions("jpg"),
        ),
        s3,
        ingest_area(sftpgo),
        db,
    )
    sftpgo.upload("ingest/ben/RAW.ARW", b"whatever", SETTLED)
    sftpgo.upload("ingest/ben/BIG.JPG", camera_jpeg(3000, 2000), SETTLED)
    worker.scan()
    assert sample("erclair_worker_files_total", outcome="rejected", reason="excluded") == excluded + 1
    assert sample("erclair_worker_jpeg_fit_total", result="fitted") == fitted + 1


def test_backlog_gauges_describe_what_is_left(worker, s3, sftpgo):
    sftpgo.upload("ingest/ana/FRESH.JPG", camera_jpeg(800, 600), datetime.now(UTC))  # not settled yet
    sftpgo.upload("ingest/ana/OLD.JPG", camera_jpeg(640, 480), SETTLED)
    worker.scan()
    assert sample("erclair_worker_ingest_pending_files") == 1
    assert sample("erclair_worker_ingest_oldest_pending_age_seconds") < 60


def test_failures_are_counted(worker, s3, monkeypatch, sftpgo):
    errors = sample("erclair_worker_errors_total", kind="consume")
    monkeypatch.setattr(worker, "digest", lambda key: 1 / 0)
    sftpgo.upload("ingest/ana/A.JPG", camera_jpeg(800, 600), SETTLED)
    worker.scan()
    assert sample("erclair_worker_errors_total", kind="consume") == errors + 1
    assert sample("erclair_worker_consume_duration_seconds_count", outcome="error") >= 1


def test_run_marks_each_completed_pass(worker, monkeypatch):
    def stop(_seconds):
        worker.running = False

    monkeypatch.setattr("erclair_worker.ingest.time.sleep", stop)
    worker.run()
    assert sample("erclair_worker_last_pass_timestamp_seconds") > 0


def test_metrics_server_exposes_build_info():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    metrics.start(port)
    body = urllib.request.urlopen(f"http://127.0.0.1:{port}/metrics", timeout=5).read().decode()
    assert "erclair_build_info{python=" in body and 'service="worker"' in body
    assert "erclair_worker_exiftool_available" in body


def test_tracing_is_off_without_an_endpoint():
    assert telemetry.init_tracing("") is False


def test_ingest_emits_spans_when_tracing_is_on(worker, s3, monkeypatch, sftpgo):
    from opentelemetry import trace
    from opentelemetry.instrumentation.botocore import BotocoreInstrumentor
    from opentelemetry.instrumentation.psycopg import PsycopgInstrumentor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    spans = InMemorySpanExporter()
    monkeypatch.setattr(
        "opentelemetry.exporter.otlp.proto.http.trace_exporter.OTLPSpanExporter", lambda endpoint: spans
    )
    assert telemetry.init_tracing("http://collector.test:4318") is True
    try:
        sftpgo.upload("ingest/ana/DSC1.JPG", camera_jpeg(800, 600), SETTLED)
        worker.scan()
        trace.get_tracer_provider().force_flush()
    finally:
        PsycopgInstrumentor().uninstrument()
        BotocoreInstrumentor().uninstrument()
    by_name = {s.name: s for s in spans.get_finished_spans()}
    assert by_name["ingest.consume"].attributes["ingest.outcome"] == "stored"
    assert by_name["ingest.consume"].attributes["photo.id"] == "p1"
    # derive runs inside the consume trace
    assert by_name["ingest.derive"].parent.span_id == by_name["ingest.consume"].context.span_id
    assert by_name["ingest.derive"].attributes["derive.result"] == "ready"
