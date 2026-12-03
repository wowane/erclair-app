"""Signing in with a second factor: the challenge after the password, then one answer checked."""

import secrets
from datetime import timedelta

from sqlalchemy import delete, select, update

from ...db import session_scope
from ...db.models import MfaChallenge, RecoveryCode, User, WebauthnCredential
from ...errors import ApiError
from ...observability import audit, metrics
from ...security import webauthn
from .email_code import email_code_ok
from .factors import (
    expired_error,
    factors_of,
    has_factor,
    mask_email,
    normalise_recovery,
    recovery_left,
    relying_party,
    sha256_hex,
    utcnow,
)
from .passkeys import check_passkey
from .totp import check_totp

LOGIN_VALID = timedelta(minutes=10)
MAX_FAILURES = 5
LOCK = timedelta(minutes=5)


def begin_login(user: User) -> dict | None:
    """The second step to answer before a session opens, or None when the account has no second factor."""
    with session_scope() as db:
        row = db.get_one(User, user.id)
        factors = factors_of(db, row)
        if not has_factor(factors):
            return None
        db.execute(
            delete(MfaChallenge).where(MfaChallenge.kind == "login", MfaChallenge.expires_at <= utcnow())
        )
        token = secrets.token_urlsafe(32)
        challenge, options = None, None
        if factors["passkeys"]:
            challenge = webauthn.new_challenge()
            allow = [
                (c.credential_id, list(c.transports or []))
                for c in db.scalars(select(WebauthnCredential).where(WebauthnCredential.user_id == user.id))
            ]
            options = webauthn.request_options(relying_party(), challenge, allow)
        db.add(
            MfaChallenge(
                id=sha256_hex(token),
                user_id=user.id,
                kind="login",
                expires_at=utcnow() + LOGIN_VALID,
                webauthn_challenge=challenge,
            )
        )
        methods = [
            m
            for m, on in (
                ("passkey", factors["passkeys"]),
                ("totp", factors["totp"]),
                ("email", factors["email"]),
            )
            if on
        ]
        if recovery_left(db, user.id):
            methods.append("recovery")
        return {
            "mfa_required": True,
            "mfa_token": token,
            "methods": methods,
            "passkey_options": options,
            "email_hint": mask_email(row.email) if factors["email"] and row.email else None,
        }


def check_recovery(db, user: User, code: str) -> bool:
    claimed = db.execute(
        update(RecoveryCode)
        .where(
            RecoveryCode.user_id == user.id,
            RecoveryCode.code_hash == sha256_hex(normalise_recovery(code)),
            RecoveryCode.used_at.is_(None),
        )
        .values(used_at=utcnow())
    )
    return claimed.rowcount == 1


def verify_login(token: str, method: str, code: str = "", credential: dict | None = None) -> User:
    """Check one answer. The user to sign in when it is right; otherwise an ApiError (the counters are kept)."""
    failure: ApiError | None = None
    with session_scope() as db:
        challenge = db.get(MfaChallenge, sha256_hex(token), with_for_update=True)
        if challenge is None or challenge.kind != "login" or challenge.expires_at <= utcnow():
            raise expired_error()
        user = db.get_one(User, challenge.user_id, with_for_update=True)
        if user.disabled:
            raise expired_error()
        now = utcnow()
        if user.mfa_locked_until and user.mfa_locked_until > now:
            metrics.MFA_ATTEMPTS.labels(method, "locked").inc()
            audit.record(
                "auth.mfa_failed",
                outcome=audit.DENIED,
                actor=user,
                detail={"method": method, "reason": "locked"},
            )
            raise ApiError(429, "mfa_locked", "Too many wrong answers. Try again in a few minutes.")
        if method == "passkey":
            ok = check_passkey(db, user, challenge, credential or {})
        elif method == "totp":
            ok = check_totp(db, user, code)
        elif method == "email":
            ok = email_code_ok(challenge, code)
        else:
            ok = check_recovery(db, user, code)
        if ok:
            user.mfa_failures, user.mfa_locked_until = 0, None
            db.delete(challenge)
            metrics.MFA_ATTEMPTS.labels(method, "success").inc()
            return user
        user.mfa_failures += 1
        metrics.MFA_ATTEMPTS.labels(method, "invalid").inc()
        audit.record(
            "auth.mfa_failed",
            outcome=audit.FAILURE,
            actor=user,
            detail={"method": method, "failures": user.mfa_failures},
        )
        if user.mfa_failures >= MAX_FAILURES:
            user.mfa_failures, user.mfa_locked_until = 0, now + LOCK
            db.delete(challenge)
            failure = ApiError(429, "mfa_locked", "Too many wrong answers. Try again in a few minutes.")
        else:
            failure = ApiError(401, "invalid_mfa_code", "This code is not right.", field="code")
    raise failure  # after the commit: the failure counted
