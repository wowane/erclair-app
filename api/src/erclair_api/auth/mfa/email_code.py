"""Codes sent by e-mail: as a factor to enrol, and as the answer to a sign-in."""

import hashlib
import hmac
import logging
import secrets
import threading
from collections.abc import Callable
from datetime import timedelta

from sqlalchemy import select

from ...db import session_scope
from ...db.models import MfaChallenge, User
from ...errors import ApiError
from ...instance import branding, settings
from ...mail import emails, limits, transport
from .factors import (
    drop_factorless_state,
    expired_error,
    factors_of,
    first_factor_codes,
    has_factor,
    secret_key,
    sha256_hex,
    store_challenge,
    take_challenge,
    utcnow,
)

log = logging.getLogger("erclair_api.mfa")

EMAIL_COOLDOWN = timedelta(seconds=30)
EMAIL_MAX_SENDS = 5
EMAIL_CODE_MINUTES = 10


def _run_in_background(job: Callable[[], None]) -> None:
    threading.Thread(target=job, daemon=True, name="mfa-mail").start()


def _code_hash(challenge_id: str, code: str) -> str:
    return hmac.new(secret_key().encode(), f"{challenge_id}:{code}".encode(), hashlib.sha256).hexdigest()


def _issue_email_code(db, row: MfaChallenge, user: User) -> Callable[[], None]:
    """Draw a code on `row` (inside the caller's session) and return the job that e-mails it."""
    now = utcnow()
    if row.email_sends >= EMAIL_MAX_SENDS or (row.email_sent_at and row.email_sent_at > now - EMAIL_COOLDOWN):
        raise ApiError(
            429, "mfa_email_too_soon", "A code was just sent. Wait a moment before asking for another."
        )
    if not user.email:
        raise ApiError(400, "mfa_needs_email", "Add an e-mail address to your account first.")
    cfg = transport.load()  # read here: the thread has no request, hence no settings
    if not cfg.ready:
        raise ApiError(409, "mail_not_configured", "E-mail sending is not configured.")
    # A new sign-in starts a new challenge, with its own count: this one is per account and per mailbox.
    if limits.reserve(db, "code", to=user.email, account=str(user.id)):
        raise ApiError(
            429,
            "mail_limit_reached",
            "Too many codes were sent today. Use another method, or try again tomorrow.",
        )
    code = f"{secrets.randbelow(10**6):06d}"
    row.email_code_hash, row.email_sent_at, row.email_sends = (
        _code_hash(row.id, code),
        now,
        row.email_sends + 1,
    )
    to = user.email
    subject, text, html = emails.verification_code(
        settings.get("locale"), user.name, code, EMAIL_CODE_MINUTES, branding.current()
    )

    def deliver() -> None:
        try:
            transport.send(to, subject, text, html, cfg, kind="code")
        except transport.MailError as e:  # the code is not logged
            log.warning("verification e-mail not sent: %s", e.code)

    return deliver


def email_code_ok(row: MfaChallenge, code: str) -> bool:
    fresh = bool(row.email_sent_at and row.email_sent_at > utcnow() - timedelta(minutes=EMAIL_CODE_MINUTES))
    if not (row.email_code_hash and fresh):
        return False
    ok = hmac.compare_digest(row.email_code_hash, _code_hash(row.id, "".join(code.split())))
    if ok:
        row.email_code_hash = None  # single use
    return ok


def email_start(user: User) -> None:
    with session_scope() as db:
        row = db.get_one(User, user.id)
        challenge = db.scalar(
            select(MfaChallenge)
            .where(MfaChallenge.user_id == user.id, MfaChallenge.kind == "email_setup")
            .with_for_update()
        )
        if challenge is None or challenge.expires_at <= utcnow():
            challenge = store_challenge(db, user.id, "email_setup")
            db.flush()
        job = _issue_email_code(db, challenge, row)
    _run_in_background(job)


def email_enable(user: User, code: str) -> dict:
    with session_scope() as db:
        row = db.get_one(User, user.id)
        challenge = take_challenge(db, user.id, "email_setup")
        if not email_code_ok(challenge, code):
            raise ApiError(400, "invalid_mfa_code", "This code is not right.", field="code")
        had = has_factor(factors_of(db, row))
        db.delete(challenge)
        row.email_2fa = True
        db.flush()
        return first_factor_codes(db, user.id, had)


def email_remove(user: User) -> None:
    with session_scope() as db:
        row = db.get_one(User, user.id)
        row.email_2fa = False
        db.flush()
        drop_factorless_state(db, row)


def email_changed(db, row: User) -> None:
    """Called when the address changed: codes must not follow it to a place the person did not choose."""
    if row.email_2fa:
        row.email_2fa = False
        db.flush()
        drop_factorless_state(db, row)


def send_login_email(token: str) -> None:
    with session_scope() as db:
        challenge = db.get(MfaChallenge, sha256_hex(token), with_for_update=True)
        if challenge is None or challenge.kind != "login" or challenge.expires_at <= utcnow():
            raise expired_error()
        user = db.get_one(User, challenge.user_id)
        if not (user.email_2fa and user.email) or user.disabled:
            raise ApiError(400, "mfa_not_enabled", "This method is not set up.")
        job = _issue_email_code(db, challenge, user)
    _run_in_background(job)
