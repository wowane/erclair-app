"""Worker configuration: environment variables, read once at start-up (`Settings.from_env`)."""

import logging
import os
import socket
from collections.abc import Mapping
from dataclasses import dataclass, field
from zoneinfo import ZoneInfo

from .media.formats import DEFAULT_IMPORT, describe_import_extensions, parse_import_extensions
from .observability import status

log = logging.getLogger("erclair_worker")

DEFAULT_CAMERA_TZ = ZoneInfo("Europe/Paris")


def zone(name: str | None) -> ZoneInfo | None:
    """The named IANA zone, or None when it is empty or unknown (the next source then applies)."""
    name = (name or "").strip()
    if not name:
        return None
    try:
        return ZoneInfo(name)
    except KeyError, ValueError, OSError:  # ZoneInfoNotFoundError is a KeyError
        log.warning("ignoring unknown time zone %r", name)
        return None


def retention_days(value: str | None) -> int:
    """`WORKER_ARCHIVE_RETENTION_DAYS`: a whole number of days, 0 = never delete; empty or invalid = 30."""
    value = (value or "").strip()
    if not value:
        return Settings.archive_retention_days
    try:
        days = int(value)
    except ValueError:
        days = -1
    if days < 0:
        log.warning("ignoring WORKER_ARCHIVE_RETENTION_DAYS=%r: expected a number of days", value)
        return Settings.archive_retention_days
    return days


@dataclass
class Settings:
    """The defaults are the ones of a local dev stack; `from_env` is what the process runs with."""

    database_url: str = ""
    # The ingest area, where cameras upload: reached through SFTPGo's HTTP API with the service account the
    # API makes (API_SFTPGO_SERVICE_*). What stores it is SFTPGo's business.
    sftpgo_url: str = "http://localhost:8080"
    sftpgo_user: str = "erclair-service"
    sftpgo_password: str = ""
    # What the app serves: only this worker writes it.
    library_bucket: str = "erclair-library"
    poll_seconds: float = 3
    settle_seconds: float = 2
    # Formats to import (JPEG only: `jpg,jpeg`); valid files of other formats are logged and dropped.
    import_extensions: frozenset[str] = field(default_factory=lambda: parse_import_extensions(DEFAULT_IMPORT))
    # Cameras write capture times in local time; recent bodies add the UTC offset, older ones
    # are assumed to be set to this zone. `WORKER_CAMERA_TIMEZONE` wins when set (ZoneInfo is immutable, so
    # reading it once is fine); otherwise the zone the admin saved applies (see `Worker.camera_tz`).
    camera_tz: ZoneInfo | None = None
    s3_endpoint: str = "http://localhost:8333"
    s3_region: str = "us-east-1"
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    # One row per host in worker_instances: the container or pod name.
    instance_id: str = field(default_factory=socket.gethostname)
    # Album archives (.zip) are deleted this many days after their last download (else their build); 0 keeps them.
    # They are built again when someone asks: a cache, never data.
    archive_retention_days: int = 30
    # Prometheus /metrics listener (0 = off) and OpenTelemetry traces (empty = off)
    metrics_port: int = 0
    otlp_endpoint: str = ""

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> Settings:
        defaults = cls()
        return cls(
            database_url=env.get("WORKER_DATABASE_URL", ""),
            sftpgo_url=env.get("WORKER_SFTPGO_URL", defaults.sftpgo_url),
            sftpgo_user=env.get("WORKER_SFTPGO_USER", defaults.sftpgo_user),
            sftpgo_password=env["WORKER_SFTPGO_PASSWORD"],
            library_bucket=env.get("WORKER_S3_LIBRARY_BUCKET", defaults.library_bucket),
            poll_seconds=float(env.get("WORKER_POLL_SECONDS", defaults.poll_seconds)),
            settle_seconds=float(env.get("WORKER_SETTLE_SECONDS", defaults.settle_seconds)),
            import_extensions=parse_import_extensions(env.get("WORKER_IMPORT_EXTENSIONS", DEFAULT_IMPORT)),
            camera_tz=zone(env.get("WORKER_CAMERA_TIMEZONE", "")),
            s3_endpoint=env.get("WORKER_S3_ENDPOINT", defaults.s3_endpoint),
            s3_region=env.get("WORKER_S3_REGION", defaults.s3_region),
            s3_access_key_id=env["WORKER_S3_ACCESS_KEY_ID"],
            s3_secret_access_key=env["WORKER_S3_SECRET_ACCESS_KEY"],
            archive_retention_days=retention_days(env.get("WORKER_ARCHIVE_RETENTION_DAYS")),
            metrics_port=int(env.get("WORKER_METRICS_PORT") or 0),
            otlp_endpoint=env.get("WORKER_OTLP_ENDPOINT", ""),
        )

    def reported(self) -> list[dict]:
        """Configuration shown on the system page (secrets: set or not, never the value)."""
        return status.config_entries(
            {
                "WORKER_POLL_SECONDS": f"{self.poll_seconds:g}",
                "WORKER_SETTLE_SECONDS": f"{self.settle_seconds:g}",
                "WORKER_IMPORT_EXTENSIONS": describe_import_extensions(self.import_extensions),
                "WORKER_CAMERA_TIMEZONE": (self.camera_tz or DEFAULT_CAMERA_TZ).key,
                "WORKER_ARCHIVE_RETENTION_DAYS": str(self.archive_retention_days),
                "WORKER_METRICS_PORT": str(self.metrics_port),
                "WORKER_OTLP_ENDPOINT": self.otlp_endpoint,
                "WORKER_DATABASE_URL": self.database_url,
                "WORKER_SFTPGO_URL": self.sftpgo_url,
                "WORKER_SFTPGO_USER": self.sftpgo_user,
                "WORKER_SFTPGO_PASSWORD": self.sftpgo_password,
                "WORKER_S3_ENDPOINT": self.s3_endpoint,
                "WORKER_S3_REGION": self.s3_region,
                "WORKER_S3_LIBRARY_BUCKET": self.library_bucket,
                "WORKER_S3_ACCESS_KEY_ID": self.s3_access_key_id,
                "WORKER_S3_SECRET_ACCESS_KEY": self.s3_secret_access_key,
            }
        )
