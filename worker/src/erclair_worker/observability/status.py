"""What this worker reports to the admin's system page (table `worker_instances`).

Same entry shape as the API (erclair_api/instance/system.py): `{group, name, value, secret, set, default}`.
Secrets are reported as set or not, never their value; the database URL loses its password.
"""

import os
import platform
import subprocess
from collections.abc import Mapping
from urllib.parse import urlsplit, urlunsplit

from ..media import metadata

# (group, environment variable, secret)
SETTINGS = (
    ("ingest", "WORKER_POLL_SECONDS", False),
    ("ingest", "WORKER_SETTLE_SECONDS", False),
    ("ingest", "WORKER_IMPORT_EXTENSIONS", False),
    ("ingest", "WORKER_CAMERA_TIMEZONE", False),
    ("archives", "WORKER_ARCHIVE_RETENTION_DAYS", False),
    ("observability", "WORKER_METRICS_PORT", False),
    ("observability", "WORKER_OTLP_ENDPOINT", False),
    ("database", "WORKER_DATABASE_URL", False),
    ("ftp", "WORKER_SFTPGO_URL", False),
    ("ftp", "WORKER_SFTPGO_USER", False),
    ("ftp", "WORKER_SFTPGO_PASSWORD", True),
    ("storage", "WORKER_S3_ENDPOINT", False),
    ("storage", "WORKER_S3_REGION", False),
    ("storage", "WORKER_S3_LIBRARY_BUCKET", False),
    ("storage", "WORKER_S3_ACCESS_KEY_ID", True),
    ("storage", "WORKER_S3_SECRET_ACCESS_KEY", True),
)


def app_version() -> str:
    """`APP_VERSION` baked into the image by CI (`X.Y.Z` or the short sha), else `dev` (Docker Compose)."""
    return os.environ.get("APP_VERSION") or "dev"


def redact_url(url: str) -> str:
    """The URL without its password (`***`)."""
    parts = urlsplit(url)
    if parts.password is None:
        return url
    host = parts.netloc.rpartition("@")[2]
    return urlunsplit(parts._replace(netloc=f"{parts.username}:***@{host}"))


def exiftool_version() -> str | None:
    if not metadata.available():
        return None
    try:
        out = subprocess.run([metadata.EXIFTOOL, "-ver"], capture_output=True, text=True, timeout=10)
    except OSError, subprocess.SubprocessError:
        return None
    return out.stdout.strip() or None


def config_entries(values: dict[str, str], env: Mapping[str, str] | None = None) -> list[dict]:
    """`values`: the effective value of each setting (defaults applied), keyed by variable."""
    env = os.environ if env is None else env
    entries = [
        _entry("runtime", "Python", platform.python_version()),
        _entry("runtime", "exiftool", exiftool_version()),
    ]
    for group, name, secret in SETTINGS:
        value = values.get(name, "")
        entries.append(
            {
                "group": group,
                "name": name,
                "value": None if secret else (redact_url(value) if name == "WORKER_DATABASE_URL" else value),
                "secret": secret,
                "set": bool(value) if secret else None,
                "default": not env.get(name),  # empty counts as unset
            }
        )
    return entries


def _entry(group: str, name: str, value: str | None) -> dict:
    return {"group": group, "name": name, "value": value, "secret": False, "set": None, "default": False}
