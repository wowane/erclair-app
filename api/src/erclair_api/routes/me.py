from flask import Blueprint, g, jsonify, request

from ..accounts import avatar, contact, email_changes
from ..accounts.users import rotate_ftp_password
from ..auth.sessions import login_required
from ..library import journal
from ..library.import_presets import set_import_preset
from ..library.space import space_view
from ..observability import audit
from ..validation import parse
from .common import paging
from .schemas import AvatarIn, EmailIn, ImportPresetIn, ProfileIn

bp = Blueprint("me", __name__, url_prefix="/api/me")


@bp.get("/space")
@login_required
def space():
    return jsonify(space_view(g.user))


@bp.post("/ftp-password")
@login_required
def ftp_password():
    password = rotate_ftp_password(g.user)
    audit.record("user.ftp_password_rotated", target=g.user)
    return jsonify(ftp_password=password)


@bp.put("/email")
@login_required
def set_email():
    """`pending`: a link was sent to the new address, which replaces the current one once it is followed. The answer
    is the same when the address belongs to somebody else (see accounts/email_changes.py)."""
    user, pending = email_changes.request(g.user, parse(EmailIn).email)
    audit.record("user.email_change_requested" if pending else "user.email_changed", target=g.user)
    return jsonify(user=user, pending=pending), 202 if pending else 200


@bp.put("/profile")
@login_required
def set_profile():
    """Name and public profile (bio and typed links), shown on the shared albums."""
    return jsonify(user=contact.update_profile(g.user, parse(ProfileIn).model_dump()))


@bp.put("/import")
@login_required
def import_settings():
    return jsonify(set_import_preset(g.user, parse(ImportPresetIn).preset))


@bp.put("/avatar")
@login_required
def set_avatar():
    return jsonify(user=avatar.set_avatar(g.user, parse(AvatarIn).image))


@bp.delete("/avatar")
@login_required
def remove_avatar():
    return jsonify(user=avatar.remove_avatar(g.user))


@bp.get("/imports")
@login_required
def imports():
    """The import log: imports (runs of uploads), newest first. Older ones with `before`."""
    limit, before = paging(20, cursor="before")
    return jsonify(journal.list_imports(g.user, limit, before))


@bp.get("/imports/<int:import_id>/files")
@login_required
def import_files(import_id: int):
    """Files of one import, newest first; `outcome` filters (stored, duplicate, rejected)."""
    limit, cursor = paging(100)
    return jsonify(journal.import_files(g.user, import_id, request.args.get("outcome", "all"), limit, cursor))
