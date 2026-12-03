"""Photographer accounts, as the admin manages them."""

import uuid

from flask import g, jsonify, request

from ...accounts import admin_profile, users
from ...auth import mfa
from ...auth.sessions import admin_required
from ...db.models import Role, User
from ...errors import ApiError
from ...instance import overview
from ...library import journal, space
from ...library.import_presets import set_import_preset
from ...observability import audit
from ...serializers import serialize_user
from ...validation import parse
from ..common import paging
from ..schemas import CreateUserIn, ImportPresetIn, UpdateUserIn
from . import bp


def _not_self(user: User) -> None:
    if user.id == g.user.id:
        raise ApiError(400, "self_action", "You cannot do this on your own account.")


@bp.get("/users")
@admin_required
def list_users():
    return jsonify(overview.admin_overview())


@bp.post("/users")
@admin_required
def create_user():
    data = parse(CreateUserIn)
    created = users.create_photographer(data.name, data.login, data.email)
    audit.record(
        "user.created", target=uuid.UUID(str(created["user"]["id"])), detail={"role": "photographer"}
    )
    return jsonify(created), 201


@bp.get("/users/<uuid:user_id>")
@admin_required
def get_user(user_id: uuid.UUID):
    user = users.get_user(user_id)
    if user.role == Role.admin:
        return jsonify(user=serialize_user(user), ftp=None, pending=[], photos=None)
    return jsonify(space.space_view(user))


@bp.get("/users/<uuid:user_id>/profile")
@admin_required
def user_profile(user_id: uuid.UUID):
    """Identity, activity and sharing of a photographer: counts and dates, no photo."""
    return jsonify(admin_profile.admin_profile(users.get_user(user_id)))


@bp.get("/users/<uuid:user_id>/imports")
@admin_required
def imports(user_id: uuid.UUID):
    limit, before = paging(20, cursor="before")
    return jsonify(journal.list_imports(users.get_user(user_id), limit, before))


@bp.get("/users/<uuid:user_id>/imports/<int:import_id>/files")
@admin_required
def import_files(user_id: uuid.UUID, import_id: int):
    limit, cursor = paging(100)
    user = users.get_user(user_id)
    return jsonify(journal.import_files(user, import_id, request.args.get("outcome", "all"), limit, cursor))


@bp.patch("/users/<uuid:user_id>")
@admin_required
def update_user(user_id: uuid.UUID):
    data = parse(UpdateUserIn)
    user = users.get_user(user_id)
    if data.disabled is not None:
        _not_self(user)
    if data.name is not None:
        user = users.rename_user(user, data.name)
        audit.record("user.renamed", target=user)
    if data.disabled is not None:
        user = users.set_disabled(user, data.disabled)
        audit.record("user.suspended" if data.disabled else "user.reactivated", target=user)
    return jsonify(user=serialize_user(user))


@bp.put("/users/<uuid:user_id>/import")
@admin_required
def import_settings(user_id: uuid.UUID):
    return jsonify(set_import_preset(users.get_user(user_id), parse(ImportPresetIn).preset))


@bp.post("/users/<uuid:user_id>/ftp-password")
@admin_required
def rotate_ftp(user_id: uuid.UUID):
    user = users.get_user(user_id)
    password = users.rotate_ftp_password(user)
    audit.record("user.ftp_password_rotated", target=user)
    return jsonify(ftp_password=password)


@bp.post("/users/<uuid:user_id>/web-password")
@admin_required
def reset_web(user_id: uuid.UUID):
    user = users.get_user(user_id)
    _not_self(user)
    if user.role == Role.admin:
        raise ApiError(
            403, "password_managed_by_config", "This password is set by the deployment configuration."
        )
    password = users.reset_web_password(user)
    audit.record("user.web_password_reset", target=user)
    return jsonify(web_password=password)


@bp.delete("/users/<uuid:user_id>/mfa")
@admin_required
def reset_mfa(user_id: uuid.UUID):
    """Remove every second factor and recovery code of an account that lost them, and sign it out everywhere."""
    user = users.get_user(user_id)
    mfa.reset_user(user)
    audit.record("mfa.reset", target=user)
    return jsonify(ok=True)


@bp.delete("/users/<uuid:user_id>")
@admin_required
def delete(user_id: uuid.UUID):
    user = users.get_user(user_id)
    _not_self(user)
    users.delete_user(user)
    audit.record("user.deleted", target=user, detail={"role": str(user.role)})
    return jsonify(ok=True)
