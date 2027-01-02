import os
import re
from dataclasses import dataclass

from .security.proxies import Networks, parse_networks


def _env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None:
        raise RuntimeError(f"Missing environment variable {name}")
    return value


def _networks(name: str) -> Networks:
    try:
        return parse_networks(_env(name, ""))
    except ValueError as error:
        raise RuntimeError(
            f"{name}: expected IP addresses or CIDR ranges, comma-separated ({error})"
        ) from None


MIN_TOKEN = 32  # characters
MAX_DAYS = 36500  # a century: beyond, Postgres runs out of dates


def _token(name: str) -> str:
    """A secret that is the only credential of what it opens: empty, or too long to be guessed.

    Only what a bearer token may hold (RFC 6750): anything else would be refused on every request."""
    value = _env(name, "").strip()
    if value and (len(value) < MIN_TOKEN or not re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", value)):
        raise RuntimeError(f"{name}: at least {MIN_TOKEN} letters and digits (openssl rand -hex 32)")
    return value


def _days(name: str) -> int:
    """A number of days, 0 when unset. Anything doubtful stops the API: this one decides what is deleted."""
    value = _env(name, "").strip() or "0"
    if not re.fullmatch(r"[0-9]{1,5}", value) or int(value) > MAX_DAYS:
        raise RuntimeError(f"{name}: a whole number of days from 0 (forever) to {MAX_DAYS}")
    return int(value)


@dataclass(frozen=True)
class Config:
    database_url: str
    secret_key: str
    cookie_secure: bool
    session_days: int

    sftpgo_url: str
    sftpgo_admin_user: str
    sftpgo_admin_password: str
    sftpgo_data_dir: str  # the folder of the ingest area on SFTPGo's disk (what cameras upload)
    # The SFTPGo account that sees the whole ingest area over HTTP: this API creates it, the worker uses it too
    sftpgo_service_user: str
    sftpgo_service_password: str

    s3_endpoint: str
    s3_public_endpoint: str
    s3_region: str
    s3_access_key_id: str
    s3_secret_access_key: str
    s3_library_bucket: str  # what the app serves (the worker writes, the API signs URLs)

    ftp_public_host: str
    ftp_public_port: int

    admin_login: str
    admin_email: str  # optional
    admin_password: str

    metrics_port: int  # Prometheus /metrics listener, 0 = disabled
    otlp_endpoint: str  # OpenTelemetry traces, empty = disabled

    invitation_email_template: str = (
        ""  # path of an HTML file replacing the invitation e-mail's body, empty = built-in
    )
    swagger_api_enabled: bool = False  # Swagger UI and OpenAPI description at /api/docs, admin only
    audit_retention_days: int = 365  # audit events older than this are purged, 0 = keep forever
    audit_stdout: bool = (
        True  # also print every audit event as one JSON line on stdout, whatever the log level
    )
    library_expiry_days: int = 0  # photos and albums older than this are due for deletion, 0 = kept forever
    library_expired_token: str = ""  # what the job that deletes them sends, empty = its routes are closed
    trusted_proxies: Networks = ()  # proxies whose X-Forwarded-For gives the client IP, empty = none

    @classmethod
    def from_env(cls) -> Config:
        return cls(
            database_url=_env("API_DATABASE_URL"),
            secret_key=_env("API_SECRET_KEY", "dev"),
            cookie_secure=_env("API_COOKIE_SECURE", "false").lower() == "true",
            session_days=int(_env("API_SESSION_DAYS", "30")),
            sftpgo_url=_env("API_SFTPGO_URL", "http://localhost:8080"),
            sftpgo_admin_user=_env("API_SFTPGO_ADMIN_USER"),
            sftpgo_admin_password=_env("API_SFTPGO_ADMIN_PASSWORD"),
            sftpgo_data_dir=_env("API_SFTPGO_DATA_DIR", "/srv/sftpgo/erclair").rstrip("/"),
            sftpgo_service_user=_env("API_SFTPGO_SERVICE_USER", "erclair-service"),
            sftpgo_service_password=_env("API_SFTPGO_SERVICE_PASSWORD"),
            s3_endpoint=_env("API_S3_ENDPOINT", "http://localhost:8333"),
            s3_public_endpoint=_env("API_S3_PUBLIC_ENDPOINT", "http://localhost:8333"),
            s3_region=_env("API_S3_REGION", "us-east-1"),
            s3_access_key_id=_env("API_S3_ACCESS_KEY_ID"),
            s3_secret_access_key=_env("API_S3_SECRET_ACCESS_KEY"),
            s3_library_bucket=_env("API_S3_LIBRARY_BUCKET", "erclair-library"),
            ftp_public_host=_env("API_FTP_PUBLIC_HOST", "127.0.0.1"),
            ftp_public_port=int(_env("API_FTP_PUBLIC_PORT", "2121")),
            admin_login=_env("API_ADMIN_LOGIN", "").strip().lower(),
            admin_email=_env("API_ADMIN_EMAIL", "").strip().lower(),
            admin_password=_env("API_ADMIN_PASSWORD", ""),
            metrics_port=int(_env("API_METRICS_PORT", "0") or 0),
            otlp_endpoint=_env("API_OTLP_ENDPOINT", ""),
            swagger_api_enabled=_env("API_SWAGGER_ENABLED", "false").lower() == "true",
            audit_retention_days=int(_env("API_AUDIT_RETENTION_DAYS", "365") or 0),
            audit_stdout=_env("API_AUDIT_STDOUT", "true").lower() == "true",
            library_expiry_days=_days("API_LIBRARY_EXPIRY_DAYS"),
            library_expired_token=_token("API_LIBRARY_EXPIRED_TOKEN"),
            trusted_proxies=_networks("API_TRUSTED_PROXIES"),
        )
