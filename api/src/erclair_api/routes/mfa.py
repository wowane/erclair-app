"""Second factors of the signed-in account. The sign-in step itself is in routes/auth.py (`/api/auth/mfa/*`).

Every change asks for the password again. Recovery codes are only ever returned once, by the call that made them."""

import uuid

from flask import Blueprint, g, jsonify

from ..auth import mfa as service
from ..auth.sessions import login_required
from ..observability import audit
from ..validation import parse
from .schemas import MfaCodeIn, MfaPasswordIn, PasskeyAddIn

bp = Blueprint("mfa", __name__, url_prefix="/api/me/mfa")


def _confirmed() -> None:
    service.require_password(g.user, parse(MfaPasswordIn).password)


@bp.get("")
@login_required
def status():
    """Which second factors the account has, and whether the deployment requires one."""
    return jsonify(service.status(g.user))


@bp.post("/totp")
@login_required
def totp_start():
    """Start setting up an authenticator app: the secret and the otpauth:// link for its QR code."""
    _confirmed()
    return jsonify(service.totp_start(g.user))


@bp.post("/totp/confirm")
@login_required
def totp_confirm():
    """Finish the authenticator app setup with the first code it shows."""
    result = service.totp_confirm(g.user, parse(MfaCodeIn).code)
    audit.record("mfa.totp_enabled")
    return jsonify(result)


@bp.delete("/totp")
@login_required
def totp_remove():
    _confirmed()
    service.totp_remove(g.user)
    audit.record("mfa.totp_removed")
    return jsonify(ok=True)


@bp.post("/passkeys/options")
@login_required
def passkey_options():
    """The options `navigator.credentials.create()` takes to register a passkey or a security key."""
    _confirmed()
    return jsonify(service.passkey_options(g.user))


@bp.post("/passkeys")
@login_required
def passkey_add():
    """Register what `navigator.credentials.create()` returned."""
    data = parse(PasskeyAddIn)
    result = service.passkey_add(g.user, data.credential, data.name)
    audit.record("mfa.passkey_added")
    return jsonify(result), 201


@bp.delete("/passkeys/<uuid:passkey_id>")
@login_required
def passkey_remove(passkey_id: uuid.UUID):
    _confirmed()
    service.passkey_remove(g.user, passkey_id)
    audit.record("mfa.passkey_removed")
    return jsonify(ok=True)


@bp.post("/email")
@login_required
def email_start():
    """Send a code to the account's address, to prove it works before it becomes a second factor."""
    _confirmed()
    service.email_start(g.user)
    return jsonify(ok=True)


@bp.post("/email/confirm")
@login_required
def email_confirm():
    """Turn the e-mailed code on as a second factor with the code that was sent."""
    result = service.email_enable(g.user, parse(MfaCodeIn).code)
    audit.record("mfa.email_enabled")
    return jsonify(result)


@bp.delete("/email")
@login_required
def email_remove():
    _confirmed()
    service.email_remove(g.user)
    audit.record("mfa.email_removed")
    return jsonify(ok=True)


@bp.post("/recovery-codes")
@login_required
def recovery_codes():
    """New recovery codes, replacing the previous ones. Shown once."""
    _confirmed()
    codes = service.regenerate_recovery_codes(g.user)
    audit.record("mfa.recovery_codes_regenerated")
    return jsonify(recovery_codes=codes)
