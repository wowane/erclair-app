"""Sign-up through an invitation link: no login, the unguessable token in the link is the credential."""

from flask import Blueprint, jsonify

from ..accounts import invitations
from ..auth.sessions import open_session, set_cookie
from ..observability import audit, metrics
from ..serializers import serialize_user
from ..validation import parse
from .schemas import AcceptInvitationIn

bp = Blueprint("join", __name__, url_prefix="/api/public/invitations")


@bp.get("/<token>")
def preview(token: str):
    return jsonify(invitations.preview(token))


@bp.post("/<token>/accept")
def accept(token: str):
    data = parse(AcceptInvitationIn)
    user, credentials = invitations.accept(token, data.name, data.login, data.password)
    metrics.LOGINS.labels("success").inc()
    audit.record("invitation.accepted", actor=user, target=user)
    session, expires = open_session(user)
    return set_cookie(jsonify(user=serialize_user(user), credentials=credentials), session, expires), 201
