"""What an account has (its factors), what the account page shows, and the state they share.

Helpers used by every factor live here too: the one-time setup challenges, recovery codes, the reset.
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from flask import current_app
from sqlalchemy import delete, func, select

from ...db import session_scope
from ...db.models import MfaChallenge, RecoveryCode, Session, User, WebauthnCredential
from ...errors import ApiError
from ...instance import settings
from ...mail import transport
from ...security import webauthn
from ...security.passwords import verify_password

SETUP_VALID = timedelta(minutes=10)
RECOVERY_COUNT = 10
_RECOVERY_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no look-alikes, like the FTP passwords


def utcnow() -> datetime:
    return datetime.now(UTC)


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def secret_key() -> str:
    return current_app.config["SECRET_KEY"]


# -- what an account has ----------------------------------------------------------------


def passkey_count(db, user_id) -> int:
    return db.scalar(
        select(func.count()).select_from(WebauthnCredential).where(WebauthnCredential.user_id == user_id)
    )


def recovery_left(db, user_id) -> int:
    return db.scalar(
        select(func.count())
        .select_from(RecoveryCode)
        .where(RecoveryCode.user_id == user_id, RecoveryCode.used_at.is_(None))
    )


def factors_of(db, user: User) -> dict:
    return {
        "totp": user.totp_enabled_at is not None,
        "passkeys": passkey_count(db, user.id),
        "email": bool(user.email_2fa and user.email),
    }


def has_factor(factors: dict) -> bool:
    return bool(factors["totp"] or factors["passkeys"] or factors["email"])


def has_second_factor(user: User) -> bool:
    with session_scope() as db:
        return has_factor(factors_of(db, db.get_one(User, user.id)))


def required() -> bool:
    return settings.get("require_2fa") == "true"


def setup_required(user: User) -> bool:
    """The deployment asks for a second factor and this account has none yet."""
    return required() and not has_second_factor(user)


def relying_party() -> webauthn.RelyingParty:
    return webauthn.relying_party(settings.get("public_url"))


def mask_email(address: str) -> str:
    local, _, domain = address.rpartition("@")
    return f"{local[:1]}***@{domain}"


def status(user: User) -> dict:
    """What the account page shows."""
    with session_scope() as db:
        row = db.get_one(User, user.id)
        factors = factors_of(db, row)
        passkeys = db.scalars(
            select(WebauthnCredential)
            .where(WebauthnCredential.user_id == user.id)
            .order_by(WebauthnCredential.created_at)
        ).all()
        left = recovery_left(db, user.id)
    enabled = has_factor(factors)
    return {
        "enabled": enabled,
        "required": required(),
        "setup_required": required() and not enabled,
        "totp": factors["totp"],
        "passkeys": [
            {
                "id": str(p.id),
                "name": p.name,
                "created_at": p.created_at.isoformat(),
                "last_used_at": p.last_used_at.isoformat() if p.last_used_at else None,
            }
            for p in passkeys
        ],
        "passkeys_available": relying_party().usable,
        "email": {
            "enabled": factors["email"],
            "address": row.email,
            "available": bool(row.email and transport.load().ready),
        },
        "recovery_remaining": left,
    }


def require_password(user: User, password: str) -> None:
    """Managing factors asks for the password again: a session alone is not enough to weaken the account."""
    if not verify_password(user.password_hash, password):
        raise ApiError(400, "wrong_password", "Password is incorrect.", field="password")


# -- recovery codes ---------------------------------------------------------------------


def normalise_recovery(code: str) -> str:
    return "".join(c for c in code.lower() if c.isalnum())


def _new_recovery_codes(db, user_id) -> list[str]:
    db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user_id))
    codes = ["".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(10)) for _ in range(RECOVERY_COUNT)]
    db.add_all(RecoveryCode(user_id=user_id, code_hash=sha256_hex(c)) for c in codes)
    return [f"{c[:5]}-{c[5:]}" for c in codes]


def regenerate_recovery_codes(user: User) -> list[str]:
    with session_scope() as db:
        if not has_factor(factors_of(db, db.get_one(User, user.id))):
            raise ApiError(409, "recovery_needs_factor", "Set up a second factor first.")
        return _new_recovery_codes(db, user.id)


def first_factor_codes(db, user_id, had_factor: bool) -> dict:
    """Recovery codes come with the first factor, so there is always a way back in."""
    return {"recovery_codes": None if had_factor else _new_recovery_codes(db, user_id)}


def drop_factorless_state(db, user: User) -> None:
    if not has_factor(factors_of(db, user)):
        db.execute(delete(RecoveryCode).where(RecoveryCode.user_id == user.id))
        user.mfa_failures, user.mfa_locked_until = 0, None


def expired_error() -> ApiError:
    return ApiError(401, "mfa_expired", "This sign-in expired. Start again.")


# -- setup challenges -------------------------------------------------------------------


def store_challenge(db, user_id, kind: str, **values) -> MfaChallenge:
    db.execute(delete(MfaChallenge).where(MfaChallenge.user_id == user_id, MfaChallenge.kind == kind))
    row = MfaChallenge(
        id=sha256_hex(secrets.token_urlsafe(32)),
        user_id=user_id,
        kind=kind,
        expires_at=utcnow() + SETUP_VALID,
        **values,
    )
    db.add(row)
    return row


def take_challenge(db, user_id, kind: str) -> MfaChallenge:
    row = db.scalar(
        select(MfaChallenge)
        .where(MfaChallenge.user_id == user_id, MfaChallenge.kind == kind)
        .with_for_update()
    )
    if row is None or row.expires_at <= utcnow():
        raise ApiError(409, "mfa_not_started", "Start the setup first.")
    return row


# -- removing everything ----------------------------------------------------------------


def reset_user(user: User) -> None:
    """Admin: the person lost every factor and every recovery code. Signs them out everywhere."""
    with session_scope() as db:
        row = db.get_one(User, user.id)
        row.totp_secret, row.totp_enabled_at, row.totp_last_step, row.email_2fa = None, None, None, False
        row.mfa_failures, row.mfa_locked_until = 0, None
        for table in (WebauthnCredential, RecoveryCode, MfaChallenge, Session):
            db.execute(delete(table).where(table.user_id == user.id))
