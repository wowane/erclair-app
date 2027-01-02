"""Forgotten password: a single-use link, sent to the account's e-mail address.

- The token is 32 random bytes; only its sha256 is stored. The link works once and for `VALID_MINUTES`.
- Asking never reveals whether an account exists: the answer is the same for an unknown login, an address
  without account, a suspended account, the admin (whose password comes from the configuration) and an
  account asked for too often. The message is sent in the background so the response time says nothing either.
- Asking again closes the previous links. At most one message per `COOLDOWN` and `MAX_PER_HOUR` per account,
  so nobody can fill a mailbox through this form; `API_MAIL_DAILY_LIMIT` applies on top (mail/limits.py).
- Choosing a new password signs the account out everywhere and closes every other link. It never signs in:
  whoever holds the link (a mailbox) still has to sign in with the new password.
- Every refusal about a link (unknown, expired, used, closed) is the same 404.
"""

import hashlib
import logging
import secrets
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, or_, select, update

from ..db import session_scope
from ..db.models import EmailChange, PasswordReset, Role, Session, User
from ..errors import ApiError
from ..instance import branding, settings
from ..mail import banner, emails, limits, transport
from ..observability import audit, metrics
from ..security.passwords import hash_password, looks_like_ftp_password

log = logging.getLogger("erclair_api.password_resets")

LINK_PATH = "/reset-password/"
VALID_MINUTES = 60
COOLDOWN = timedelta(minutes=2)
MAX_PER_HOUR = 5


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


def available() -> bool:
    """Whether the instance can send the link: the login page only offers the form then."""
    return transport.load().ready


def _run_in_background(job: Callable[[], None]) -> None:
    threading.Thread(target=job, daemon=True, name="password-reset-mail").start()


def _close_resets(user_id, db) -> None:
    db.execute(
        update(PasswordReset)
        .where(PasswordReset.user_id == user_id, PasswordReset.used_at.is_(None))
        .values(used_at=_now())
    )


def close_open(user_id, db) -> None:
    """Make every open link of this account useless (after a password or e-mail change): password resets, and the
    confirmation of a new address."""
    _close_resets(user_id, db)
    db.execute(delete(EmailChange).where(EmailChange.user_id == user_id))


def _eligible(user: User | None) -> bool:
    return bool(user and user.email and not user.disabled and user.role != Role.admin)


def request(identifier: str) -> None:
    """Send a link to the account behind this login or e-mail address, when there is one. Never says which."""
    metrics.PASSWORD_RESETS.labels("requested").inc()
    identifier = identifier.strip().lower()
    if not identifier or not available():
        return
    token = secrets.token_urlsafe(32)
    now = _now()
    with session_scope() as db:
        user = db.scalar(select(User).where(or_(User.login == identifier, User.email == identifier)).limit(1))
        if not _eligible(user):
            return
        assert user is not None
        recent = db.scalars(
            select(PasswordReset.created_at).where(
                PasswordReset.user_id == user.id, PasswordReset.created_at > now - timedelta(hours=1)
            )
        ).all()
        if len(recent) >= MAX_PER_HOUR or any(c > now - COOLDOWN for c in recent):
            return
        if limits.reserve(db, "reset", to=user.email, account=str(user.id)):
            return
        _close_resets(user.id, db)
        db.add(
            PasswordReset(
                user_id=user.id, token_hash=_hash(token), expires_at=now + timedelta(minutes=VALID_MINUTES)
            )
        )
        to, name, login = user.email, user.name, user.login
        target = user
    audit.record("auth.password_reset_requested", actor=None, target=target)
    link = settings.get("public_url") + LINK_PATH + token
    subject, text, html = emails.password_reset(
        settings.get("locale"),
        name,
        login,
        link,
        VALID_MINUTES,
        settings.get("reset_email_html"),
        banner.url(settings.get("public_url")),
        branding.current(),
    )
    cfg = transport.load()  # read here: the thread has no request, hence no settings

    def deliver() -> None:
        try:
            transport.send(to, subject, text, html, cfg, kind="reset")
        except transport.MailError as e:  # no address, no link in the log
            log.warning("password reset e-mail not sent: %s", e.code)
        else:
            metrics.PASSWORD_RESETS.labels("sent").inc()

    _run_in_background(deliver)


def _invalid() -> ApiError:
    metrics.PASSWORD_RESETS.labels("invalid").inc()
    return ApiError(404, "invalid_reset", "This password reset link is not valid.")


def check(token: str) -> None:
    """What the reset page asks before showing its form."""
    with session_scope() as db:
        row = db.execute(
            select(PasswordReset.expires_at, PasswordReset.used_at, User.disabled, User.role)
            .join(User, User.id == PasswordReset.user_id)
            .where(PasswordReset.token_hash == _hash(token))
        ).first()
    if row is None or row.used_at or row.expires_at <= _now() or row.disabled or row.role == Role.admin:
        raise _invalid()


def complete(token: str, new_password: str) -> None:
    """Set the new password. The link is claimed atomically, so it works once even when two requests race."""
    check(token)
    if looks_like_ftp_password(new_password):
        from ..accounts.users import raise_reserved_password

        raise_reserved_password("new_password")
    with session_scope() as db:
        user_id = db.scalar(
            update(PasswordReset)
            .where(
                PasswordReset.token_hash == _hash(token),
                PasswordReset.used_at.is_(None),
                PasswordReset.expires_at > _now(),
            )
            .values(used_at=_now())
            .returning(PasswordReset.user_id)
        )
        if user_id is None:
            raise _invalid()
        db.get_one(User, user_id).password_hash = hash_password(new_password)
        db.query(Session).where(Session.user_id == user_id).delete()
        close_open(user_id, db)
    metrics.PASSWORD_RESETS.labels("completed").inc()
    audit.record("auth.password_reset_completed", actor=None, target=user_id)
