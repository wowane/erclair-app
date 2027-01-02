"""Confirming a new e-mail address, without a session: the unguessable token in the e-mailed link is the credential."""

from flask import Blueprint, jsonify

from ..accounts import email_changes
from ..observability import audit

bp = Blueprint("email_change", __name__, url_prefix="/api/public/email-change")


@bp.get("/<token>")
def preview(token: str):
    return jsonify(email_changes.preview(token))


@bp.post("/<token>")
def confirm(token: str):
    user = email_changes.confirm(token)
    audit.record("user.email_changed", actor=user, target=user)
    return jsonify(ok=True)
