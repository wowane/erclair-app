"""Audit trail: who did what to whom, when and from where, for the actions that matter for security.

Two copies of every event:
- the `audit_events` table (append-only: nothing here updates or deletes a row, except the retention purge),
  listed and exported from the admin space;
- one JSON line on stdout through the `erclair.audit` logger, whatever the log level, so the trail also lives
  outside the database (`API_AUDIT_STDOUT=false` turns it off).

An event never carries a password, token, code or secret value: `detail` holds names and counts only.
Recording never breaks the action it describes: a failure is logged loudly and swallowed.
"""

import csv
import io
import json
import logging
import sys
import time
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

from flask import g, has_request_context, request
from sqlalchemy import delete, select

from ..config import Config
from ..db import pagination, session_scope
from ..db.models import AuditEvent, User
from ..errors import ApiError
from ..security.proxies import Networks, client_address
from . import metrics

log = logging.getLogger("erclair_api")
trail = logging.getLogger("erclair.audit")
trail.propagate = False  # its own level and handler: LOG_LEVEL must not silence it

SUCCESS, FAILURE, DENIED = "success", "failure", "denied"
OUTCOMES = (SUCCESS, FAILURE, DENIED)

# Every action, as `<area>.<verb>`. The list is closed: it bounds the metric labels and the admin filter.
ACTIONS = (
    # sign-in
    "auth.login",
    "auth.login_failed",
    "auth.mfa_failed",
    "auth.logout",
    "auth.password_changed",
    "auth.password_reset_requested",
    "auth.password_reset_completed",
    "access.denied",
    # second factors
    "mfa.totp_enabled",
    "mfa.totp_removed",
    "mfa.passkey_added",
    "mfa.passkey_removed",
    "mfa.email_enabled",
    "mfa.email_removed",
    "mfa.recovery_codes_regenerated",
    "mfa.reset",  # by an admin
    # accounts
    "user.created",
    "user.renamed",
    "user.suspended",
    "user.reactivated",
    "user.deleted",
    "user.email_change_requested",
    "user.email_changed",
    "user.web_password_reset",  # by an admin
    "user.ftp_password_rotated",
    "invitation.created",
    "invitation.resent",
    "invitation.revoked",
    "invitation.accepted",
    "signup.requested",
    "signup.completed",
    # instance
    "settings.updated",
    "mail.banner_changed",
    "branding.image_changed",
    "mail.test_sent",
    "audit.exported",
    # data
    "album.deleted",
    "album.shared",
    "album.unshared",
    "album.downloaded",
    "share.unlock_failed",
    "photos.deleted",
    "photos.removed_from_album",
    "photos.added_to_album",
    "library.purged",  # expired photos and albums, by the scheduled job
)

_UNSET = object()
_PURGE_EVERY = 3600.0
_last_purge = 0.0


def init_app(cfg: Config) -> None:
    """Route the audit logger to stdout (unless disabled), at a level `LOG_LEVEL` does not touch."""
    for handler in list(trail.handlers):
        trail.removeHandler(handler)
    trail.setLevel(logging.INFO)
    if cfg.audit_stdout:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(message)s"))
        trail.addHandler(handler)
    else:
        trail.addHandler(logging.NullHandler())


def client_ip(trusted: Networks) -> str | None:
    """The address the current request comes from, seen through the `trusted` proxies."""
    address = client_address(request.remote_addr, request.headers.get("X-Forwarded-For", ""), trusted)
    return address[:45] if address else None


def _who(user) -> tuple[uuid.UUID | None, str | None]:
    if user is None:
        return None, None
    if isinstance(user, User):
        return user.id, user.login
    return user, None  # a bare id: the login is looked up when it is still there


def record(
    action: str,
    *,
    outcome: str = SUCCESS,
    target: User | uuid.UUID | None = None,
    actor=_UNSET,
    actor_login: str | None = None,
    detail: dict | None = None,
) -> None:
    """Append an event. `actor` defaults to the signed-in user (None when nobody is: a failed sign-in).
    `actor_login` is the identifier typed in a failed sign-in, cut to 64 characters."""
    assert action in ACTIONS and outcome in OUTCOMES, (action, outcome)
    try:
        cfg: Config = _config()
        if actor is _UNSET:
            actor = g.get("user") if has_request_context() else None
        actor_id, login = _who(actor)
        target_id, target_login = _who(target)
        ip = agent = None
        if has_request_context():
            ip = client_ip(cfg.trusted_proxies)
            agent = (request.headers.get("User-Agent") or "")[:200] or None
        with session_scope() as db:
            if actor_id and login is None:
                login = db.scalar(select(User.login).where(User.id == actor_id))
            if target_id and target_login is None:
                target_login = db.scalar(select(User.login).where(User.id == target_id))
            event = AuditEvent(
                action=action,
                outcome=outcome,
                actor_id=actor_id,
                actor_login=shown[:64] if (shown := login or actor_login) else None,
                target_id=target_id,
                target_login=target_login,
                ip=ip,
                user_agent=agent,
                detail=detail or None,
            )
            db.add(event)
            db.flush()
            db.refresh(event)
            line = serialize(event)
        metrics.AUDIT_EVENTS.labels(action, outcome).inc()
        trail.info(json.dumps({"audit": True, **line}, separators=(",", ":"), default=str))
        _purge_sometimes(cfg)
    except Exception:  # an audit failure must not undo or block the action itself
        log.exception("could not record audit event %s", action)


def _config() -> Config:
    from flask import current_app

    return current_app.config["CFG"]


def serialize(e: AuditEvent) -> dict:
    return {
        "id": e.id,
        "at": e.at.isoformat(),
        "action": e.action,
        "outcome": e.outcome,
        "actor_id": str(e.actor_id) if e.actor_id else None,
        "actor_login": e.actor_login,
        "target_id": str(e.target_id) if e.target_id else None,
        "target_login": e.target_login,
        "ip": e.ip,
        "user_agent": e.user_agent,
        "detail": e.detail,
    }


# -- retention ----------------------------------------------------------------------------


def purge(retention_days: int) -> int:
    """Delete events older than the retention (0 = keep everything). Returns how many went."""
    if retention_days <= 0:
        return 0
    cutoff = datetime.now(UTC) - timedelta(days=retention_days)
    with session_scope() as db:
        return db.execute(delete(AuditEvent).where(AuditEvent.at < cutoff)).rowcount or 0


def _purge_sometimes(cfg: Config) -> None:
    """At most once an hour per process, so the table needs no cron job."""
    global _last_purge
    if time.monotonic() - _last_purge < _PURGE_EVERY:
        return
    _last_purge = time.monotonic()
    purge(cfg.audit_retention_days)


# -- reading ------------------------------------------------------------------------------


def _filtered(query, action: str | None, user: str | None, since: datetime | None, until: datetime | None):
    if action:
        query = query.where(AuditEvent.action == action)
    if user:
        like = f"%{user.strip().lower()[:64]}%"
        query = query.where(AuditEvent.actor_login.ilike(like) | AuditEvent.target_login.ilike(like))
    if since:
        query = query.where(AuditEvent.at >= since)
    if until:
        query = query.where(AuditEvent.at < until)
    return query


def parse_date(value: str | None, field: str) -> datetime | None:
    """An ISO date or datetime from a query string; a date without offset is UTC."""
    if not value:
        return None
    try:
        at = datetime.fromisoformat(value)
    except ValueError:
        raise ApiError(400, "invalid_input", "Invalid date.", field=field) from None
    return at if at.tzinfo else at.replace(tzinfo=UTC)


def check_action(action: str | None) -> str | None:
    if action and action not in ACTIONS:
        raise ApiError(400, "invalid_input", "Unknown action.", field="action")
    return action or None


def listing(
    limit: int,
    cursor: str | None,
    action: str | None = None,
    user: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> dict:
    """Events, newest first, paged with an opaque cursor."""
    limit = pagination.page_limit(limit, 200)
    query = _filtered(select(AuditEvent), action, user, since, until)
    if cursor:
        at, event_id = pagination.decode_cursor(cursor, int)
        query = query.where(pagination.older_than(AuditEvent.at, AuditEvent.id, at, event_id))
    with session_scope() as db:
        rows = db.scalars(query.order_by(AuditEvent.at.desc(), AuditEvent.id.desc()).limit(limit + 1)).all()
    page, more = pagination.split_page(rows, limit)
    return {
        "events": [serialize(e) for e in page],
        "actions": list(ACTIONS),
        "next_cursor": pagination.encode_cursor(page[-1].at, page[-1].id) if more else None,
    }


EXPORT_FIELDS = (
    "id",
    "at",
    "action",
    "outcome",
    "actor_login",
    "actor_id",
    "target_login",
    "target_id",
    "ip",
    "user_agent",
    "detail",
)


def export(
    fmt: str,
    action: str | None = None,
    user: str | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
) -> Iterator[str]:
    """Every matching event, oldest first, as CSV or JSON lines, read in batches."""
    query = _filtered(select(AuditEvent), action, user, since, until).order_by(AuditEvent.id)
    last = 0
    if fmt == "csv":
        yield _csv_line(EXPORT_FIELDS)
    while True:
        with session_scope() as db:
            rows = db.scalars(query.where(AuditEvent.id > last).limit(500)).all()
        if not rows:
            return
        for e in rows:
            row = serialize(e)
            if fmt == "csv":
                yield _csv_line([_cell(row[f]) for f in EXPORT_FIELDS])
            else:
                yield json.dumps(row, separators=(",", ":")) + "\n"
        last = rows[-1].id


def _csv_line(values) -> str:
    out = io.StringIO()
    csv.writer(out).writerow(values)
    return out.getvalue()


def _cell(value) -> str:
    """A CSV cell that a spreadsheet will not run as a formula (user agents and logins are client-supplied)."""
    text = (
        json.dumps(value, separators=(",", ":"))
        if isinstance(value, dict)
        else ("" if value is None else str(value))
    )
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text
