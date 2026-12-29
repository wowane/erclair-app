"""Prometheus metrics of the ingest worker, served on `WORKER_METRICS_PORT` (0 = off) at `/metrics`.

A worker is a single process, so plain `prometheus_client` metrics (plus the standard process and
GC ones). Everything is prefixed `erclair_worker_`; labels are enums only (never a user, file name
or photo id). The photographer-level totals live in the API's `erclair_photos*` gauges.
"""

import logging
import platform
import time

from prometheus_client import Counter, Gauge, Histogram, start_http_server

from ..media import metadata
from .status import app_version

log = logging.getLogger("erclair_worker")

QUICK = (0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60)
SLOW = (1, 2, 5, 10, 30, 60, 120, 300, 600, 1800, 3600)

FILES = Counter(
    "erclair_worker_files",
    "Files taken from the ingest area, by what became of them. `reason` is set for rejected files "
    "(excluded, unsupported, mismatch, incomplete).",
    ["outcome", "reason"],  # stored|duplicate|rejected|unknown_user
)
UPLOADED_BYTES = Counter("erclair_worker_uploaded_bytes", "Bytes received from cameras (stored files).")
STORED_BYTES = Counter(
    "erclair_worker_stored_bytes", "Original bytes written to the library, after import limits.", ["format"]
)
JPEG_FIT = Counter(
    "erclair_worker_jpeg_fit", "JPEGs checked against the photographer's import limits.", ["result"]
)  # fitted|unchanged|error
CONSUME_DURATION = Histogram(
    "erclair_worker_consume_duration_seconds",
    "Time to take one file from the ingest area to a stored photo (derive excluded).",
    ["outcome"],
    buckets=QUICK,
)
DERIVE = Counter(
    "erclair_worker_derive", "Derive step results.", ["format", "result"]
)  # ready|failed|deleted
DERIVE_DURATION = Histogram(
    "erclair_worker_derive_duration_seconds",
    "Thumbnail, web size, blurhash and metadata build time.",
    ["format"],
    buckets=QUICK,
)
UPLOAD_TO_READY = Histogram(
    "erclair_worker_upload_to_ready_seconds",
    "From the camera finishing the upload to the photo being ready in the gallery.",
    buckets=SLOW,
)
BACKFILL = Counter("erclair_worker_backfill_photos", "Photos derived by the backfill (left processing).")
SCAN_DURATION = Histogram(
    "erclair_worker_scan_duration_seconds", "One pass over the ingest area.", buckets=QUICK
)
ERRORS = Counter(
    "erclair_worker_errors", "Failures that did not stop the worker.", ["kind"]
)  # consume|list|database|loop|archive
ARCHIVES = Counter(
    "erclair_worker_archives",
    "Album archives (.zip) handled, by kind (jpeg|raw|guest) and result "
    "(built|reused|failed|discarded|stopped).",
    ["kind", "result"],
)
ARCHIVE_DURATION = Histogram(
    "erclair_worker_archive_duration_seconds",
    "Time to build (or reuse) one album archive.",
    ["kind"],
    buckets=SLOW,
)
ARCHIVE_BYTES = Counter(
    "erclair_worker_archive_bytes", "Bytes of album archives written to the library.", ["kind"]
)
ARCHIVES_EXPIRED = Counter(
    "erclair_worker_archives_expired",
    "Album archives deleted after WORKER_ARCHIVE_RETENTION_DAYS without download.",
)
DB_RECONNECTS = Counter("erclair_worker_db_reconnects", "Database reconnections after a lost connection.")
LAST_PASS = Gauge(
    "erclair_worker_last_pass_timestamp_seconds", "Unix time of the last completed pass (0 = none yet)."
)
PENDING = Gauge("erclair_worker_ingest_pending_files", "Files waiting in the ingest area (last listing).")
OLDEST_PENDING = Gauge(
    "erclair_worker_ingest_oldest_pending_age_seconds",
    "Age of the oldest file waiting in the ingest area (0 when empty).",
)
EXIFTOOL = Gauge("erclair_worker_exiftool_available", "1 when exiftool is installed.")
BUILD_INFO = Gauge("erclair_build_info", "Running version (always 1).", ["service", "version", "python"])


def start(port: int) -> None:
    """Describe this worker and start the `/metrics` listener (daemon thread)."""
    BUILD_INFO.labels("worker", app_version(), platform.python_version()).set(1)
    EXIFTOOL.set(1 if metadata.available() else 0)
    LAST_PASS.set(0)
    start_http_server(port)
    log.info("metrics on :%d/metrics", port)


def pass_done() -> None:
    LAST_PASS.set(time.time())
