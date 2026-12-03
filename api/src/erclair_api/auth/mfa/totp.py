"""Authenticator app (TOTP): enrol, remove, and check a code at sign-in."""

from sqlalchemy import update

from ...db import session_scope
from ...db.models import User
from ...errors import ApiError
from ...instance import branding
from ...security import secrets_box, totp
from .factors import drop_factorless_state, factors_of, first_factor_codes, has_factor, secret_key, utcnow

_TOTP_PURPOSE = b"erclair totp secret"


def totp_start(user: User) -> dict:
    with session_scope() as db:
        row = db.get_one(User, user.id)
        if row.totp_enabled_at:
            raise ApiError(409, "mfa_already", "An authenticator app is already set up.")
        secret = totp.new_secret()
        row.totp_secret = secrets_box.encrypt(secret, secret_key(), _TOTP_PURPOSE)
        account = row.login
    # ":" separates the issuer from the account in the label an authenticator app reads.
    issuer = branding.current().name.replace(":", " ")
    return {"secret": secret, "uri": totp.uri(secret, account, issuer)}


def _totp_secret(row: User) -> str | None:
    return secrets_box.decrypt(row.totp_secret, secret_key(), _TOTP_PURPOSE) if row.totp_secret else None


def totp_confirm(user: User, code: str) -> dict:
    with session_scope() as db:
        row = db.get_one(User, user.id)
        secret = _totp_secret(row)
        if row.totp_enabled_at or secret is None:
            raise ApiError(409, "mfa_not_started", "Start the setup first.")
        step = totp.matching_step(secret, code)
        if step is None:
            raise ApiError(400, "invalid_mfa_code", "This code is not right.", field="code")
        had = has_factor(factors_of(db, row))
        row.totp_enabled_at, row.totp_last_step = utcnow(), step
        db.flush()
        return first_factor_codes(db, user.id, had)


def totp_remove(user: User) -> None:
    with session_scope() as db:
        row = db.get_one(User, user.id)
        row.totp_secret, row.totp_enabled_at, row.totp_last_step = None, None, None
        db.flush()
        drop_factorless_state(db, row)


def check_totp(db, user: User, code: str) -> bool:
    secret = _totp_secret(user) if user.totp_enabled_at else None
    step = totp.matching_step(secret, code) if secret else None
    if step is None:
        return False
    # Claimed atomically: the same code, answered twice at once, works once.
    claimed = db.execute(
        update(User)
        .where(User.id == user.id, (User.totp_last_step.is_(None)) | (User.totp_last_step < step))
        .values(totp_last_step=step)
    )
    return claimed.rowcount == 1
