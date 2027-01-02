"""Changing the e-mail address of an account: the new one is stored once a link sent to it is followed.

An account's address receives its password-reset links and sign-in codes, and nobody else can use it: claiming
somebody's mailbox would be enough to write to them or to keep them from signing up.

- Until then nothing changes: the account keeps its address. A new request replaces the one before, even when its
  mailbox was written to too often for another message, and saving the current address again cancels it.
- The answer never tells whether the address belongs to another account: that one receives nothing.
- Each request is counted like a sign-up (mail/limits.py): both write to an address nobody has confirmed.
- Changing the password drops the request: whoever made it may not be the account's owner.
- Without e-mail set up there is no link to send, nor any message the address could receive: it changes at once.
  So does removing it.
"""

import hashlib
import logging
import secrets
import threading
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select

from ..db import session_scope
from ..db.models import EmailChange, Role, User
from ..errors import ApiError
from ..instance import branding, settings
from ..mail import banner, emails, limits, transport
from ..serializers import serialize_user
from . import users

log = logging.getLogger("erclair_api.email_changes")

LINK_PATH = "/confirm-email/"
VALID_HOURS = 24


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _now() -> datetime:
    return datetime.now(UTC)


def _run_in_background(job: Callable[[], None]) -> None:
    threading.Thread(target=job, daemon=True, name="email-change-mail").start()


def purge(db) -> None:
    """An address nobody confirmed is not kept."""
    db.execute(delete(EmailChange).where(EmailChange.expires_at <= _now()))


def request(user: User, email: str | None) -> tuple[dict, bool]:
    """The account, and whether its new address waits for a confirmation."""
    if user.role == Role.admin:
        raise ApiError(400, "managed_by_deployment", "The administrator's e-mail is set by the deployment.")
    email = (email or "").strip().lower() or None
    cfg = transport.load()  # read here: the thread has no request, hence no settings
    with session_scope() as db:
        row = db.get_one(User, user.id)
        if email is None or email == row.email or not cfg.ready:
            # Even when the address stays the same: saving it again is how a mistyped one is undone.
            db.execute(delete(EmailChange).where(EmailChange.user_id == row.id))
            users.set_email(db, row, email)
            return serialize_user(row), False
        refused = limits.reserve(db, "email_change", to=email, account=str(row.id))
        if refused is None:
            token = secrets.token_urlsafe(32)
            db.execute(delete(EmailChange).where(EmailChange.user_id == row.id))
            db.add(
                EmailChange(
                    user_id=row.id,
                    email=email,
                    token_hash=_hash(token),
                    expires_at=_now() + timedelta(hours=VALID_HOURS),
                )
            )
        elif refused == "mailbox":
            # Answered as if the link had been sent: the one of another address must not outlive this request.
            db.execute(delete(EmailChange).where(EmailChange.user_id == row.id, EmailChange.email != email))
        taken = db.scalar(select(User.id).where(User.email == email)) is not None
    if refused == "mailbox":  # asked for too often, maybe by others: the answer must not tell
        return serialize_user(row), True
    if refused:
        raise ApiError(
            429, "email_change_limit", "Too many address changes today. Try again tomorrow.", field="email"
        )
    public_url = settings.get("public_url")
    subject, text, html = emails.email_change(
        settings.get("locale"),
        public_url + LINK_PATH + token,
        VALID_HOURS,
        banner.url(public_url),
        branding.current(),
    )

    def deliver() -> None:
        if taken:
            return
        try:
            transport.send(email, subject, text, html, cfg, kind="email_change")
        except transport.MailError as e:  # no address, no link in the log
            log.warning("address confirmation e-mail not sent: %s", e.code)

    _run_in_background(deliver)
    return serialize_user(row), True


# -- following the link -----------------------------------------------------------------


def _invalid() -> ApiError:
    return ApiError(404, "invalid_email_change", "This confirmation link is not valid.")


def preview(token: str) -> dict:
    """What the page shows before anything is confirmed: opening a link must not be enough, mail filters do it."""
    with session_scope() as db:
        email = db.scalar(
            select(EmailChange.email)
            .join(User, User.id == EmailChange.user_id)
            .where(
                EmailChange.token_hash == _hash(token),
                EmailChange.expires_at > _now(),
                User.disabled.is_(False),
            )
        )
    if email is None:
        raise _invalid()
    return {"email": email}


def confirm(token: str) -> User:
    """Give the account its new address. The link is used up in the same transaction: it works once, and still does
    if the change is refused (the address got an account since)."""
    with session_scope() as db:
        change = db.execute(
            delete(EmailChange)
            .where(EmailChange.token_hash == _hash(token), EmailChange.expires_at > _now())
            .returning(EmailChange.user_id, EmailChange.email)
        ).first()
        user = db.get(User, change.user_id) if change else None
        if change is None or user is None or user.disabled:
            raise _invalid()
        users.set_email(db, user, change.email)
    return user
