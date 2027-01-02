"""Open sign-up, without a session: the unguessable token in the e-mailed link is the credential."""

from flask import Blueprint, current_app, jsonify, request

from ..accounts import signups
from ..auth.sessions import open_session, set_cookie
from ..observability import audit, metrics
from ..security.proxies import client_group
from ..serializers import serialize_user
from ..validation import parse
from .schemas import AcceptInvitationIn, SignupIn

bp = Blueprint("signup", __name__, url_prefix="/api/public/signup")


@bp.post("")
def request_signup_link():
    """Always the same answer: nothing says whether the address has an account (see accounts/signups.py)."""
    trusted = current_app.config["CFG"].trusted_proxies
    visitor = client_group(request.remote_addr, request.headers.get("X-Forwarded-For", ""), trusted)
    signup_id = signups.request(parse(SignupIn).email, visitor)
    if signup_id:
        audit.record("signup.requested", actor=None, detail={"signup_id": str(signup_id)})
    return jsonify(ok=True), 202


@bp.get("/<token>")
def preview(token: str):
    return jsonify(signups.preview(token))


@bp.post("/<token>/accept")
def accept(token: str):
    data = parse(AcceptInvitationIn)
    user, credentials = signups.accept(token, data.name, data.login, data.password)
    metrics.LOGINS.labels("success").inc()
    audit.record("signup.completed", actor=user, target=user)
    session, expires = open_session(user)
    return set_cookie(jsonify(user=serialize_user(user), credentials=credentials), session, expires), 201
