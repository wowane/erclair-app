from flask import Blueprint, g, jsonify, request
from sqlalchemy import select

from ..accounts.users import change_password as set_password
from ..auth import mfa
from ..auth.sessions import COOKIE, close_session, current_user, login_required, open_session, set_cookie
from ..db import session_scope
from ..db.models import User
from ..errors import ApiError
from ..instance.system import app_version
from ..observability import audit, metrics
from ..security.passwords import DUMMY_HASH, verify_password
from ..serializers import serialize_user
from ..validation import parse
from .schemas import LoginIn, MfaTokenIn, MfaVerifyIn, PasswordChangeIn

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@bp.post("/login")
def login():
    data = parse(LoginIn)
    with session_scope() as db:
        user = db.scalar(select(User).where(User.login == data.login.strip().lower()))
    ok = verify_password(user.password_hash if user else DUMMY_HASH, data.password)
    typed = data.login.strip().lower()
    if not user or not ok:
        metrics.LOGINS.labels("invalid").inc()
        audit.record(
            "auth.login_failed",
            outcome=audit.FAILURE,
            actor=user,
            actor_login=mfa.mask_email(typed) if "@" in typed else typed,  # people type their address too
            detail={"reason": "invalid_credentials"},
        )
        raise ApiError(401, "invalid_credentials", "Incorrect login or password.")
    if user.disabled:
        metrics.LOGINS.labels("disabled").inc()
        audit.record("auth.login_failed", outcome=audit.DENIED, actor=user, detail={"reason": "disabled"})
        raise ApiError(403, "disabled", "This account is suspended. Contact your administrator.")
    step = mfa.begin_login(user)
    if step:  # the password was right, a second factor answers before the session opens
        metrics.LOGINS.labels("mfa_required").inc()
        return jsonify(step)
    return _sign_in(user, "password")


def _sign_in(user: User, method: str):
    token, expires = open_session(user)
    metrics.LOGINS.labels("success").inc()
    audit.record("auth.login", actor=user, detail={"method": method})
    return set_cookie(
        jsonify(user=serialize_user(user), mfa_setup_required=mfa.setup_required(user)), token, expires
    )


@bp.post("/mfa/verify")
def verify_mfa():
    """Second step of a sign-in: one answer (authenticator code, passkey, e-mailed code or recovery code)."""
    data = parse(MfaVerifyIn)
    return _sign_in(mfa.verify_login(data.mfa_token, data.method, data.code, data.credential), data.method)


@bp.post("/mfa/email")
def send_mfa_email():
    """Send the sign-in code to the account's e-mail address."""
    mfa.send_login_email(parse(MfaTokenIn).mfa_token)
    return jsonify(ok=True)


@bp.post("/logout")
def logout():
    if user := current_user():
        audit.record("auth.logout", actor=user)
    close_session(request.cookies.get(COOKIE))
    resp = jsonify(ok=True)
    resp.delete_cookie(COOKIE, path="/")
    return resp


@bp.get("/me")
@login_required
def me():
    return jsonify(
        user=serialize_user(g.user), mfa_setup_required=mfa.setup_required(g.user), api_version=app_version()
    )


@bp.post("/password")
@login_required
def change_password():
    data = parse(PasswordChangeIn)
    try:
        set_password(g.user, data.current_password, data.new_password)
    except ApiError:
        audit.record("auth.password_changed", outcome=audit.FAILURE)
        raise
    audit.record("auth.password_changed")
    return jsonify(ok=True)
