"""Instance settings: variables an admin can change at run time.

Each setting resolves in this order: the environment variable when it is set (the deployment
decides, the admin sees it locked), else the value saved from the admin space (table
`instance_settings`), else the built-in default. An empty variable counts as unset.

Secret settings (`secret=True`: SMTP password, mail API key) are stored encrypted (secrets_box.py) and
never leave the API: the listing only says whether they are set.

The worker applies the same order to its own `WORKER_CAMERA_TIMEZONE` (erclair_worker/ingest.py) and the web
to `WEB_LOCALE` (through the public `/api/public/instance`): the API reads `API_CAMERA_TIMEZONE` and `API_LOCALE`
to tell the admin the setting is locked, so each value goes in the file of every service that reads it.
"""

import ipaddress
import os
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from email.utils import parseaddr
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import current_app, has_request_context, request
from sqlalchemy import select

from ..db import session_scope
from ..db.models import InstanceSetting
from ..errors import ApiError
from ..mail import emails
from ..security import secrets_box
from ..validation import is_email
from . import brand
from .themes import CUSTOM_THEME, DEFAULT_THEME, THEMES, check_colors


def _timezone(value: str) -> str:
    try:
        return ZoneInfo(value).key
    except (ZoneInfoNotFoundError, ValueError, OSError) as e:
        raise ValueError("Unknown time zone (use an IANA name such as Europe/Paris).") from e


@dataclass(frozen=True)
class Definition:
    key: str
    env: str
    default: str
    check: Callable[[str], str]  # returns the normalised value or raises ValueError
    choices: tuple[str, ...] | None = None  # shown as a closed list in the UI
    secret: bool = False  # encrypted at rest, never returned by the API


LOCALES = ("en", "fr")


def _locale(value: str) -> str:
    value = value.strip().lower()
    if value not in LOCALES:
        raise ValueError("Unsupported language.")
    return value


MAIL_PROVIDERS = ("none", "smtp", "api")
SMTP_SECURITIES = ("starttls", "tls", "none")
_HOST_RE = re.compile(
    r"^(?=.{1,253}$)[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?(\.[A-Za-z0-9]([A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$"
)


def _choice(*allowed: str, what: str) -> Callable[[str], str]:
    def check(value: str) -> str:
        value = value.strip().lower()
        if value not in allowed:
            raise ValueError(f"Unsupported {what}.")
        return value

    return check


def _public_url(value: str) -> str:
    parts = urlsplit(value.strip())
    if parts.scheme not in ("http", "https") or not parts.netloc or parts.query or parts.fragment:
        raise ValueError("Use the address people open in their browser, such as https://photos.example.com.")
    return f"{parts.scheme}://{parts.netloc}{parts.path.rstrip('/')}"


def _sender(value: str) -> str:
    value = value.strip()
    address = parseaddr(value)[1]
    if "\n" in value or "\r" in value or not is_email(address):
        raise ValueError('Use an address such as "Photos <noreply@example.com>".')
    return value


def _smtp_host(value: str) -> str:
    value = value.strip()
    try:
        ipaddress.ip_address(value)
    except ValueError:
        if not _HOST_RE.match(value):
            raise ValueError("Not a valid host name.") from None
    return value


def _api_url(value: str) -> str:
    parts = urlsplit(value.strip())
    host = parts.hostname or ""
    secure = parts.scheme == "https" or (parts.scheme == "http" and is_private_host(host))
    if not secure or parts.query or parts.fragment or parts.username or parts.password:
        raise ValueError("Use the HTTPS address of the API (plain HTTP only on a private network).")
    return value.strip()


def is_private_host(host: str) -> bool:
    """Loopback, private address, or a bare name (a service on the same network)."""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return "." not in host or host.lower() == "localhost"
    return ip.is_loopback or ip.is_private


def _port(value: str) -> str:
    if not value.strip().isdigit() or not 1 <= int(value) <= 65535:
        raise ValueError("A port between 1 and 65535.")
    return str(int(value))


def _whole(lowest: int, highest: int, what: str) -> Callable[[str], str]:
    def check(value: str) -> str:
        value = value.strip()
        if not (value.isascii() and value.isdigit()) or not lowest <= int(value) <= highest:
            raise ValueError(f"A number of {what} between {lowest} and {highest}.")
        return str(int(value))

    return check


MAX_INVITATION_DAYS = 90
MAX_DAILY_EMAILS = 100_000
MAX_ACCOUNTS = 100_000


def _text(limit: int) -> Callable[[str], str]:
    def check(value: str) -> str:
        value = value.strip()
        if len(value) > limit or any(c in value for c in "\r\n\0"):
            raise ValueError("Invalid value.")
        return value

    return check


MAX_ANALYTICS_SCRIPT = 20_000


def _analytics_script(value: str) -> str:
    """Tracking code run on every page: `<script>` tags as vendors give them, or bare JavaScript."""
    value = value.strip()
    if len(value) > MAX_ANALYTICS_SCRIPT or "\0" in value:
        raise ValueError("Invalid value.")
    if value.startswith("<") and "<script" not in value.lower():
        raise ValueError("Paste <script> tags, or plain JavaScript.")
    return value


DEFINITIONS = (
    Definition("locale", "API_LOCALE", "en", _locale, choices=LOCALES),
    Definition("camera_timezone", "API_CAMERA_TIMEZONE", "Europe/Paris", _timezone),
    # Where invitation links point: the address of the web app as people open it.
    Definition("public_url", "API_PUBLIC_URL", "http://localhost:3001", _public_url),
    # How long an invitation link works. Applies to the invitations created or re-sent from then on.
    Definition("invitation_days", "API_INVITATION_VALID_DAYS", "7", _whole(1, MAX_INVITATION_DAYS, "days")),
    # Every account must have a second factor (mfa.py): "true" sends whoever has none to set one up first.
    Definition(
        "require_2fa", "API_REQUIRE_2FA", "false", _choice("false", "true", what="value"), ("false", "true")
    ),
    # Open sign-up (accounts/signups.py): anyone with an e-mail address can create a photographer account, within
    # these limits. The last one covers every e-mail a visitor can trigger (mail/limits.py), 0 = no limit.
    Definition(
        "signup_enabled",
        "API_SIGNUP_ENABLED",
        "false",
        _choice("false", "true", what="value"),
        ("false", "true"),
    ),
    Definition(
        "signup_daily_emails", "API_SIGNUP_DAILY_EMAILS", "50", _whole(1, MAX_DAILY_EMAILS, "e-mails")
    ),
    Definition("signup_max_accounts", "API_SIGNUP_MAX_ACCOUNTS", "100", _whole(1, MAX_ACCOUNTS, "accounts")),
    Definition("mail_daily_limit", "API_MAIL_DAILY_LIMIT", "0", _whole(0, MAX_DAILY_EMAILS, "e-mails")),
    # HTML of the invitation e-mail. Admin-only (no variable): empty = the built-in message.
    Definition("invitation_email_html", "", "", emails.check_template),
    # Same for the password-reset e-mail.
    Definition("reset_email_html", "", "", emails.check_reset_template),
    # Admin-only (no variable). Public by nature: the web app puts it in the pages it serves.
    Definition("analytics_script", "", "", _analytics_script),
    # White label (brand.py), admin-only and public too. An empty text means erclair's own.
    Definition("brand_name", "", "", brand.check_line(brand.MAX_NAME)),
    Definition("brand_tagline", "", "", brand.check_line(brand.MAX_TAGLINE)),
    Definition("brand_logo_name", "", "true", _choice("false", "true", what="value"), ("false", "true")),
    Definition(
        "theme",
        "",
        DEFAULT_THEME,
        _choice(*THEMES, CUSTOM_THEME, what="theme"),
        (*THEMES, CUSTOM_THEME),
    ),
    Definition("theme_colors", "", "", check_colors),
    Definition("footer_text", "", "", brand.check_line(brand.MAX_FOOTER_TEXT)),
    Definition("footer_links", "", "", brand.check_links),
    Definition("footer_signature", "", "true", _choice("false", "true", what="value"), ("false", "true")),
    Definition(
        "mail_provider",
        "API_MAIL_PROVIDER",
        "none",
        _choice(*MAIL_PROVIDERS, what="provider"),
        MAIL_PROVIDERS,
    ),
    Definition("mail_from", "API_MAIL_FROM", "", _sender),
    Definition("smtp_host", "API_SMTP_HOST", "", _smtp_host),
    Definition("smtp_port", "API_SMTP_PORT", "587", _port),
    Definition(
        "smtp_security",
        "API_SMTP_SECURITY",
        "starttls",
        _choice(*SMTP_SECURITIES, what="mode"),
        SMTP_SECURITIES,
    ),
    Definition("smtp_user", "API_SMTP_USER", "", _text(255)),
    Definition("smtp_password", "API_SMTP_PASSWORD", "", _text(500), secret=True),
    # HTTP API in the format of Resend (the default endpoint); any service accepting it works.
    Definition("mail_api_url", "API_MAIL_API_URL", "https://api.resend.com/emails", _api_url),
    Definition("mail_api_key", "API_MAIL_API_KEY", "", _text(500), secret=True),
)
BY_KEY = {d.key: d for d in DEFINITIONS}


def _from_env(d: Definition, env: Mapping[str, str]) -> str | None:
    raw = (env.get(d.env) or "").strip()
    if not raw:
        return None
    try:
        return d.check(raw)
    except ValueError:
        return None  # a bad variable must not take the page down: fall through to the next source


_CACHE = "erclair.instance_settings"  # in the request's environ: gone with the request


def stored() -> Mapping[str, str]:
    """Saved values, secrets decrypted (one that cannot be decrypted counts as unset). Read once per request (a
    page asks for many settings), afresh outside one."""
    if not has_request_context():
        return _read()
    if _CACHE not in request.environ:
        request.environ[_CACHE] = _read()
    return request.environ[_CACHE]


def _read() -> dict[str, str]:
    with session_scope() as db:
        # Only listed settings: the same table holds the instance's pictures (images.py), not read here.
        query = select(InstanceSetting).where(InstanceSetting.key.in_(BY_KEY))
        rows = {s.key: s.value for s in db.scalars(query)}
    secret_key = current_app.config["SECRET_KEY"]
    for key in [k for k in rows if k in BY_KEY and BY_KEY[k].secret]:
        plain = secrets_box.decrypt(rows[key], secret_key)
        if plain is None:
            del rows[key]
        else:
            rows[key] = plain
    return rows


def resolve(d: Definition, saved: Mapping[str, str], env: Mapping[str, str]) -> tuple[str, str]:
    """(value, source) with source one of `env`, `admin`, `default`."""
    if (value := _from_env(d, env)) is not None:
        return value, "env"
    if d.key in saved:
        try:
            return d.check(saved[d.key]), "admin"
        except ValueError:
            pass
    return d.default, "default"


def get(key: str, env: Mapping[str, str] | None = None) -> str:
    return resolve(BY_KEY[key], stored(), os.environ if env is None else env)[0]


def values(*keys: str, env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Several settings at once, read in one query."""
    env = os.environ if env is None else env
    saved = stored()
    return {k: resolve(BY_KEY[k], saved, env)[0] for k in keys}


def listing(env: Mapping[str, str] | None = None) -> list[dict]:
    env = os.environ if env is None else env
    saved = stored()
    out = []
    for d in DEFINITIONS:
        value, source = resolve(d, saved, env)
        entry = {
            "key": d.key,
            "env": d.env,
            "value": value,
            "source": source,
            "locked": source == "env",
            "default": d.default,
            "choices": list(d.choices) if d.choices else None,
            "secret": d.secret,
        }
        if d.secret:  # the value never leaves the process: only whether there is one
            entry.update(set=bool(value), value=None, default=None)
        out.append(entry)
    return out


def update(changes: dict[str, str | None], env: Mapping[str, str] | None = None) -> list[dict]:
    """Save values (`None` = back to the default). Refuses unknown keys, bad values and locked settings."""
    env = os.environ if env is None else env
    clean: dict[str, str | None] = {}
    for key, raw in changes.items():
        d = BY_KEY.get(key)
        if d is None:
            raise ApiError(400, "invalid_input", "Unknown setting.", field=key)
        if _from_env(d, env) is not None:
            raise ApiError(409, "setting_locked", f"{d.env} is set in the environment.", field=key)
        try:
            clean[key] = None if raw is None else d.check(raw)
            if d.secret and clean[key] == "":
                clean[key] = None  # an empty secret is no secret
        except ValueError as e:
            raise ApiError(400, "invalid_input", str(e), field=key) from e
    secret_key = current_app.config["SECRET_KEY"]
    with session_scope() as db:
        for key, value in clean.items():
            if value is not None and BY_KEY[key].secret:
                value = secrets_box.encrypt(value, secret_key)
            row = db.get(InstanceSetting, key)
            if value is None:
                if row is not None:
                    db.delete(row)
            elif row is None:
                db.add(InstanceSetting(key=key, value=value))
            else:
                row.value = value
    if has_request_context():
        request.environ.pop(_CACHE, None)
    return listing(env)
