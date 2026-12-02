"""Passkeys and security keys (WebAuthn): enrol, remove, and check an assertion at sign-in."""

import uuid

from sqlalchemy import select

from ...db import session_scope
from ...db.models import MfaChallenge, User, WebauthnCredential
from ...errors import ApiError
from ...instance import branding
from ...security import webauthn
from .factors import (
    drop_factorless_state,
    factors_of,
    first_factor_codes,
    has_factor,
    passkey_count,
    relying_party,
    store_challenge,
    take_challenge,
    utcnow,
)

MAX_PASSKEYS = 10


def passkey_options(user: User) -> dict:
    rp = relying_party()
    if not rp.usable:
        raise ApiError(409, "passkeys_unavailable", "Passkeys need the site to be opened over HTTPS.")
    issuer = branding.current().name
    with session_scope() as db:
        existing = list(
            db.scalars(select(WebauthnCredential.credential_id).where(WebauthnCredential.user_id == user.id))
        )
        if len(existing) >= MAX_PASSKEYS:
            raise ApiError(409, "too_many_passkeys", "That is enough keys: remove one first.")
        challenge = webauthn.new_challenge()
        store_challenge(db, user.id, "webauthn", webauthn_challenge=challenge)
        return webauthn.creation_options(
            rp, user.id.bytes, user.login, user.name, challenge, existing, issuer
        )


def passkey_add(user: User, credential: dict, name: str) -> dict:
    rp = relying_party()
    try:
        response = credential["response"]
        client_data = webauthn.unb64u(response["clientDataJSON"])
        attestation = webauthn.unb64u(response["attestationObject"])
        raw_transports = credential.get("transports") or []
        transports = [t for t in raw_transports if isinstance(t, str) and len(t) < 20][:6]
    except KeyError, TypeError, webauthn.WebAuthnError:
        raise ApiError(400, "invalid_passkey", "This key could not be read.") from None
    with session_scope() as db:
        challenge = take_challenge(db, user.id, "webauthn")
        had = has_factor(factors_of(db, db.get_one(User, user.id)))
        try:
            found = webauthn.verify_registration(
                rp, challenge.webauthn_challenge or b"", client_data, attestation
            )
        except webauthn.WebAuthnError as e:
            raise ApiError(400, "invalid_passkey", "This key could not be verified.") from e
        if db.scalar(
            select(WebauthnCredential.id).where(WebauthnCredential.credential_id == found.credential_id)
        ):
            raise ApiError(409, "invalid_passkey", "This key is already registered.")
        if passkey_count(db, user.id) >= MAX_PASSKEYS:
            raise ApiError(409, "too_many_passkeys", "That is enough keys: remove one first.")
        db.delete(challenge)
        db.add(
            WebauthnCredential(
                user_id=user.id,
                credential_id=found.credential_id,
                public_key=found.public_key,
                sign_count=found.sign_count,
                transports=transports,
                name=name.strip() or "Passkey",
            )
        )
        db.flush()
        return first_factor_codes(db, user.id, had)


def passkey_remove(user: User, credential_id: uuid.UUID) -> None:
    with session_scope() as db:
        row = db.scalar(
            select(WebauthnCredential).where(
                WebauthnCredential.id == credential_id, WebauthnCredential.user_id == user.id
            )
        )
        if row is None:
            raise ApiError(404, "not_found", "Not found.")
        db.delete(row)
        db.flush()
        drop_factorless_state(db, db.get_one(User, user.id))


def check_passkey(db, user: User, challenge: MfaChallenge, credential: dict) -> bool:
    try:
        response = credential["response"]
        raw_id = webauthn.unb64u(credential["id"])
        client_data = webauthn.unb64u(response["clientDataJSON"])
        auth_data = webauthn.unb64u(response["authenticatorData"])
        signature = webauthn.unb64u(response["signature"])
    except KeyError, TypeError, webauthn.WebAuthnError:
        return False
    row = db.scalar(
        select(WebauthnCredential).where(
            WebauthnCredential.user_id == user.id, WebauthnCredential.credential_id == raw_id
        )
    )
    if row is None or challenge.webauthn_challenge is None:
        return False
    try:
        count = webauthn.verify_assertion(
            relying_party(),
            challenge.webauthn_challenge,
            row.public_key,
            row.sign_count,
            client_data,
            auth_data,
            signature,
        )
    except webauthn.WebAuthnError:
        return False
    row.sign_count, row.last_used_at = count, utcnow()
    return True
