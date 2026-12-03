"""Forgotten password, without a session: the unguessable token in the e-mailed link is the credential."""

from flask import Blueprint, jsonify

from ..auth import password_resets
from ..validation import parse
from .schemas import PasswordResetIn, PasswordResetRequestIn

bp = Blueprint("password_reset", __name__, url_prefix="/api/public/password-reset")


@bp.post("")
def request_link():
    """Always the same answer: nothing says whether an account exists (see password_resets.py)."""
    password_resets.request(parse(PasswordResetRequestIn).identifier)
    return jsonify(ok=True), 202


@bp.get("/<token>")
def check_link(token: str):
    password_resets.check(token)
    return jsonify(ok=True)


@bp.post("/<token>")
def choose_password(token: str):
    password_resets.complete(token, parse(PasswordResetIn).new_password)
    return jsonify(ok=True)
