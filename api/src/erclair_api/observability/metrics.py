"""Prometheus metrics, served on their own port (`API_METRICS_PORT`, 0 = off) at `/metrics`.

Three families, all prefixed `erclair_`:
- **HTTP and dependencies** (`erclair_api_*`): requests, latency, in-flight, API error codes, logins,
  SFTPGo calls, SQL latency, DB connections in use. Counted in each process that serves requests.
- **Business gauges** (`erclair_photos`, `erclair_users`…): read from Postgres at scrape time
  (cached `BUSINESS_TTL` seconds), by `BusinessCollector`. They describe the whole system, not this
  process: with several API replicas, aggregate them with `max`, not `sum`.
- `erclair_build_info`.

Gunicorn runs several processes: they write to `PROMETHEUS_MULTIPROC_DIR` (set by the image's start
command) and gunicorn's master serves the merged view (see `gunicorn.conf.py`). Under `flask run`
(single process) the server starts from `create_app`. Labels are bounded on purpose (route
templates, error codes, enums): never a user, e-mail, album or photo id.
"""

import logging
import os
import platform
import threading
import time

from flask import Flask, g, request
from prometheus_client import REGISTRY, CollectorRegistry, Counter, Gauge, Histogram, start_http_server
from prometheus_client.core import GaugeMetricFamily
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.pool import NullPool

from ..instance.system import app_version

log = logging.getLogger("erclair_api")

BUSINESS_TTL = 15.0
LATENCY_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10)

HTTP_REQUESTS = Counter("erclair_api_http_requests", "HTTP requests handled.", ["method", "route", "status"])
HTTP_DURATION = Histogram(
    "erclair_api_http_request_duration_seconds",
    "HTTP request latency, routing to response.",
    ["method", "route"],
    buckets=LATENCY_BUCKETS,
)
HTTP_IN_PROGRESS = Gauge(
    "erclair_api_http_requests_in_progress",
    "HTTP requests being handled.",
    multiprocess_mode="livesum",
)
API_ERRORS = Counter("erclair_api_errors", "Errors answered with a stable error code.", ["code"])
LOGINS = Counter("erclair_api_logins", "Login attempts.", ["result"])  # success|invalid|disabled|mfa_required
PASSWORD_RESETS = Counter(
    "erclair_api_password_resets", "Forgotten-password steps.", ["step"]
)  # requested|sent|completed|invalid
SIGNUPS = Counter("erclair_api_signups", "Open sign-up steps.", ["step"])  # requested|sent|completed|invalid
MAILS = Counter(
    "erclair_api_mails", "E-mails handed to the mail service.", ["kind", "result"]
)  # kind: invitation|signup|email_change|reset|code|test; result: sent (accepted by the service)|failed (mail/transport.py)
MAIL_LIMITED = Counter(
    "erclair_api_mail_limited", "E-mails visitors asked for, refused by a limit.", ["kind", "limit"]
)  # kind: signup|email_change|reset|code; limit: mailbox|account|client|signups|total (mail/limits.py)
# Exposed at 0 from the start: an alert on a rare event must see its first one (increase() needs a value before it).
for _kind in ("invitation", "signup", "email_change", "reset", "code", "test"):
    for _result in ("sent", "failed"):
        MAILS.labels(_kind, _result)
for _kind, _limits in (
    ("signup", ("mailbox", "client", "signups", "total")),
    ("email_change", ("mailbox", "account", "signups", "total")),
    ("reset", ("mailbox", "account", "total")),
    ("code", ("mailbox", "account", "total")),
):
    for _limit in _limits:
        MAIL_LIMITED.labels(_kind, _limit)
MFA_ATTEMPTS = Counter(
    "erclair_api_mfa_attempts", "Second-factor answers at sign-in.", ["method", "result"]
)  # method: totp|passkey|email|recovery; result: success|invalid|locked
AUDIT_EVENTS = Counter(
    "erclair_api_audit_events", "Audit events recorded.", ["action", "outcome"]
)  # action: the closed list in audit.py; outcome: success|failure|denied
GUEST_UNLOCKS = Counter(
    "erclair_api_guest_unlocks", "Shared-album password attempts.", ["result"]
)  # success|wrong_password|not_found
SFTPGO_REQUESTS = Counter(
    "erclair_api_sftpgo_requests",
    "Calls to SFTPGo's HTTP API (accounts and ingest area).",
    ["method", "status"],
)  # status: HTTP code, or `error` when unreachable
SFTPGO_DURATION = Histogram(
    "erclair_api_sftpgo_request_duration_seconds",
    "SFTPGo HTTP API latency.",
    ["method"],
    buckets=LATENCY_BUCKETS,
)
DB_QUERY_DURATION = Histogram(
    "erclair_api_db_query_duration_seconds", "SQL statement latency.", buckets=LATENCY_BUCKETS
)
DB_CONNECTIONS = Gauge(
    "erclair_api_db_connections_in_use",
    "Database connections checked out of the pool.",
    multiprocess_mode="livesum",
)


def multiprocess() -> bool:
    return bool(os.environ.get("PROMETHEUS_MULTIPROC_DIR"))


# -- instrumentation ----------------------------------------------------------------------------
def init_app(app: Flask) -> None:
    """Request metrics. Must run before the other `before_request` hooks so they are measured too."""

    @app.before_request
    def start_timer():
        g.metrics_start = time.perf_counter()
        HTTP_IN_PROGRESS.inc()

    @app.after_request
    def record(response):
        route = request.url_rule.rule if request.url_rule else "unmatched"
        HTTP_REQUESTS.labels(request.method, route, str(response.status_code)).inc()
        start = g.get("metrics_start")
        if start is not None:
            HTTP_DURATION.labels(request.method, route).observe(time.perf_counter() - start)
        return response

    @app.teardown_request
    def done(_exc):
        if "metrics_start" in g:
            HTTP_IN_PROGRESS.dec()


def instrument_engine(engine: Engine) -> None:
    @event.listens_for(engine, "before_cursor_execute")
    def before(conn, _cursor, _statement, _parameters, _context, _executemany):
        conn.info["query_start"] = time.perf_counter()

    @event.listens_for(engine, "after_cursor_execute")
    def after(conn, _cursor, _statement, _parameters, _context, _executemany):
        started = conn.info.pop("query_start", None)
        if started is not None:
            DB_QUERY_DURATION.observe(time.perf_counter() - started)

    @event.listens_for(engine, "checkout")
    def checkout(*_):
        DB_CONNECTIONS.inc()

    @event.listens_for(engine, "checkin")
    def checkin(*_):
        DB_CONNECTIONS.dec()


# -- business gauges ----------------------------------------------------------------------------
class BusinessCollector:
    """Counts read from Postgres on scrape, on a short-lived connection (no pool: one query batch every `BUSINESS_TTL` seconds)."""

    def __init__(self, database_url: str, ttl: float = BUSINESS_TTL):
        self._url = database_url
        self._ttl = ttl
        self._engine: Engine | None = None
        self._lock = threading.Lock()
        self._cached_at = float("-inf")
        self._cached: list | None = None

    def collect(self):
        yield self._build_info()
        with self._lock:
            if time.monotonic() - self._cached_at > self._ttl:
                self._cached = self._query()
                self._cached_at = time.monotonic()
            families = self._cached
        up = GaugeMetricFamily("erclair_business_db_up", "1 when the business gauges could be read.")
        up.add_metric([], 1 if families is not None else 0)
        yield up
        yield from families or []

    @staticmethod
    def _build_info():
        info = GaugeMetricFamily(
            "erclair_build_info", "Running version (always 1).", labels=["service", "version", "python"]
        )
        info.add_metric(["api", app_version(), platform.python_version()], 1)
        return info

    def close(self) -> None:
        if self._engine is not None:
            self._engine.dispose()
            self._engine = None

    def _query(self) -> list | None:
        try:
            if self._engine is None:
                self._engine = create_engine(self._url, poolclass=NullPool)
            with self._engine.connect() as c:
                return self._families(c)
        except Exception:
            log.exception("could not read business metrics from the database")
            return None

    @staticmethod
    def _families(c) -> list:
        users = GaugeMetricFamily("erclair_users", "Accounts.", labels=["role", "state"])
        for role, disabled, n in c.execute(
            text("SELECT role::text, disabled, count(*) FROM users GROUP BY 1, 2")
        ):
            users.add_metric([role, "suspended" if disabled else "active"], n)

        photos = GaugeMetricFamily("erclair_photos", "Photos in the library.", labels=["status", "format"])
        size = GaugeMetricFamily("erclair_photos_stored_bytes", "Original bytes stored.", labels=["format"])
        stored: dict[str, int] = {}
        for status, fmt, n, nbytes in c.execute(
            text("SELECT status::text, format::text, count(*), sum(size_bytes) FROM photos GROUP BY 1, 2")
        ):
            photos.add_metric([status, fmt], n)
            stored[fmt] = stored.get(fmt, 0) + int(nbytes or 0)
        for fmt, nbytes in stored.items():
            size.add_metric([fmt], nbytes)

        oldest = GaugeMetricFamily(
            "erclair_photos_oldest_processing_age_seconds",
            "Age of the oldest photo still processing (0 when none): a stuck pipeline grows it.",
        )
        oldest.add_metric(
            [],
            float(
                c.scalar(
                    text(
                        "SELECT coalesce(extract(epoch FROM now() - min(created_at)), 0) "
                        "FROM photos WHERE status = 'processing'"
                    )
                )
            ),
        )

        albums, shared, protected = c.execute(
            text("SELECT count(*), count(share_slug), count(share_password_hash) FROM albums")
        ).one()
        album_families = [
            _gauge("erclair_albums", "Albums.", albums),
            _gauge("erclair_albums_shared", "Albums with a public link.", shared),
            _gauge("erclair_albums_password_protected", "Shared albums behind a password.", protected),
        ]
        sessions = _gauge(
            "erclair_sessions_active",
            "Unexpired login sessions.",
            c.scalar(text("SELECT count(*) FROM sessions WHERE expires_at > now()")),
        )

        workers = GaugeMetricFamily(
            "erclair_workers_registered", "Ingest workers on the system page.", labels=["state"]
        )
        online, offline = c.execute(
            text(
                "SELECT count(*) FILTER (WHERE last_seen_at > now() - interval '2 minutes'), "
                "count(*) FILTER (WHERE last_seen_at <= now() - interval '2 minutes') FROM worker_instances"
            )
        ).one()
        workers.add_metric(["online"], online)
        workers.add_metric(["offline"], offline)
        return [users, photos, size, oldest, *album_families, sessions, workers]


def _gauge(name: str, doc: str, value) -> GaugeMetricFamily:
    g_ = GaugeMetricFamily(name, doc)
    g_.add_metric([], value)
    return g_


# -- server -------------------------------------------------------------------------------------
def serve(port: int, database_url: str):
    """Start the `/metrics` listener (any path answers) in a daemon thread; returns its server."""
    if multiprocess():
        from prometheus_client import multiprocess as mp

        registry = CollectorRegistry()
        mp.MultiProcessCollector(registry)
    else:
        registry = REGISTRY  # also carries the process and GC collectors
    registry.register(BusinessCollector(database_url))
    server, _thread = start_http_server(port, registry=registry)
    log.info("metrics on :%d/metrics", port)
    return server
