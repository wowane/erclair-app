"""What the admin's system page shows: version and configuration of the API and workers.

Configuration is reported as a list of entries `{group, name, value, secret, default}`:
- `name` is the environment variable (or the runtime component, e.g. `Python`);
- secrets never leave the process: `value` is null and only whether they are set is reported;
- URLs carrying credentials are shown with the password replaced by `***`;
- `default` is true when the variable is not set and the code's default applies.

The worker reports its own entries in the same shape (see erclair_worker/observability/status.py).
"""

import os
import platform
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import make_url, select, text

from ..config import Config
from ..db import session_scope
from ..db.models import WorkerInstance
from . import settings

# A worker beats every few seconds, and at least once per file while it works through a burst.
WORKER_ONLINE_WITHIN = timedelta(minutes=2)
STARTED_AT = datetime.now(UTC)


def app_version() -> str:
    """`APP_VERSION` baked into the image by CI (`X.Y.Z` or the short sha), else `dev` (Docker Compose)."""
    return os.environ.get("APP_VERSION") or "dev"


@dataclass(frozen=True)
class Setting:
    group: str
    name: str  # environment variable
    field: str  # Config attribute
    secret: bool = False


SETTINGS = (
    Setting("database", "API_DATABASE_URL", "database_url"),
    Setting("auth", "API_SECRET_KEY", "secret_key", secret=True),
    Setting("auth", "API_COOKIE_SECURE", "cookie_secure"),
    Setting("auth", "API_SESSION_DAYS", "session_days"),
    Setting("auth", "API_ADMIN_LOGIN", "admin_login"),
    Setting("auth", "API_ADMIN_EMAIL", "admin_email"),
    Setting("auth", "API_ADMIN_PASSWORD", "admin_password", secret=True),
    Setting("ftp", "API_SFTPGO_URL", "sftpgo_url"),
    Setting("ftp", "API_SFTPGO_ADMIN_USER", "sftpgo_admin_user"),
    Setting("ftp", "API_SFTPGO_ADMIN_PASSWORD", "sftpgo_admin_password", secret=True),
    Setting("ftp", "API_SFTPGO_SERVICE_USER", "sftpgo_service_user"),
    Setting("ftp", "API_SFTPGO_SERVICE_PASSWORD", "sftpgo_service_password", secret=True),
    Setting("ftp", "API_SFTPGO_DATA_DIR", "sftpgo_data_dir"),
    Setting("ftp", "API_FTP_PUBLIC_HOST", "ftp_public_host"),
    Setting("ftp", "API_FTP_PUBLIC_PORT", "ftp_public_port"),
    Setting("api", "API_SWAGGER_ENABLED", "swagger_api_enabled"),
    Setting("api", "API_TRUSTED_PROXIES", "trusted_proxies"),
    Setting("audit", "API_AUDIT_RETENTION_DAYS", "audit_retention_days"),
    Setting("audit", "API_AUDIT_STDOUT", "audit_stdout"),
    Setting("observability", "API_METRICS_PORT", "metrics_port"),
    Setting("observability", "API_OTLP_ENDPOINT", "otlp_endpoint"),
    Setting("storage", "API_S3_ENDPOINT", "s3_endpoint"),
    Setting("storage", "API_S3_PUBLIC_ENDPOINT", "s3_public_endpoint"),
    Setting("storage", "API_S3_REGION", "s3_region"),
    Setting("storage", "API_S3_LIBRARY_BUCKET", "s3_library_bucket"),
    Setting("storage", "API_S3_ACCESS_KEY_ID", "s3_access_key_id", secret=True),
    Setting("storage", "API_S3_SECRET_ACCESS_KEY", "s3_secret_access_key", secret=True),
    Setting("storage", "API_LIBRARY_EXPIRY_DAYS", "library_expiry_days"),
    Setting("storage", "API_LIBRARY_EXPIRED_TOKEN", "library_expired_token", secret=True),
)


def redact_url(url: str) -> str:
    """The URL without its password (`***`), so it can be shown and logged."""
    if not url:
        return url
    return make_url(url).render_as_string(hide_password=True)


def _display(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, tuple):
        return ", ".join(map(str, value))
    return str(value)


def config_entries(cfg: Config, env: Mapping[str, str] | None = None) -> list[dict]:
    env = os.environ if env is None else env
    entries = []
    for s in SETTINGS:
        value = getattr(cfg, s.field)
        if s.secret:
            shown = None
        elif s.name == "API_DATABASE_URL":
            shown = redact_url(value)
        else:
            shown = _display(value)
        entries.append(
            {
                "group": s.group,
                "name": s.name,
                "value": shown,
                "secret": s.secret,
                "set": bool(value) if s.secret else None,
                "default": s.name not in env,
            }
        )
    return entries


# Instance settings the API reports itself (the web reports WEB_LOCALE, the worker WORKER_CAMERA_TIMEZONE).
SETTING_GROUPS = {
    "public_url": "auth",
    "invitation_days": "auth",
    "require_2fa": "auth",
    "signup_enabled": "auth",
    "mail_daily_limit": "mail",
    "mail_provider": "mail",
}


def setting_entries(env: Mapping[str, str] | None = None) -> list[dict]:
    """The instance settings that only the API reads (public URL, e-mail), whatever their source."""
    env = os.environ if env is None else env
    saved = settings.stored()
    group, entries = "auth", []
    for d in settings.DEFINITIONS:
        if d.key in ("locale", "camera_timezone") or not d.env:
            continue
        group = SETTING_GROUPS.get(d.key, group)
        value, _ = settings.resolve(d, saved, env)
        entries.append(
            {
                "group": group,
                "name": d.env,
                "value": None if d.secret else value,
                "secret": d.secret,
                "set": bool(value) if d.secret else None,
                "default": d.env not in env or not env[d.env].strip(),
            }
        )
    return entries


def runtime_entries() -> list[dict]:
    with session_scope() as db:
        schema = db.scalar(text("SELECT version_num FROM alembic_version"))
    return [
        _runtime("Python", platform.python_version()),
        _runtime("Alembic", schema),
    ]


def _runtime(name: str, value: str | None) -> dict:
    return {"group": "runtime", "name": name, "value": value, "secret": False, "set": None, "default": False}


def workers(now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(UTC)
    with session_scope() as db:
        rows = db.scalars(select(WorkerInstance).order_by(WorkerInstance.id)).all()
        return [
            {
                "id": w.id,
                "version": w.version,
                "started_at": w.started_at.isoformat(),
                "last_seen_at": w.last_seen_at.isoformat(),
                "online": now - w.last_seen_at <= WORKER_ONLINE_WITHIN,
                "config": w.config,
            }
            for w in rows
        ]


def overview(cfg: Config) -> dict:
    return {
        "api": {
            "version": app_version(),
            "started_at": STARTED_AT.isoformat(),
            "config": runtime_entries() + config_entries(cfg) + setting_entries(),
        },
        "workers": workers(),
    }
