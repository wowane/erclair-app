"""The expiry of the library, for the scheduled job that applies it (library/expiry.py): token only, no session."""

from flask import Blueprint, jsonify

from ..auth.sessions import library_token_required
from ..errors import ApiError
from ..library import expiry
from ..observability import audit

bp = Blueprint("library", __name__, url_prefix="/api/library")


@bp.get("/expired")
@library_token_required
def expired():
    """How many photos and albums have expired, and the size of the originals. Nothing is deleted."""
    return jsonify(expiry.count_expired())


@bp.delete("/expired")
@library_token_required
def delete_expired():
    """Delete expired photos and albums for good, and every .zip archive, a limited number per call.

    Call again while `remaining` is true. `refused` counts those the storage did not delete: they are kept, and tried
    again by a later call. How long photos are kept is the instance's setting, never the caller's."""
    try:
        deleted = expiry.delete_expired()
    except ApiError as e:
        audit.record("library.purged", outcome=audit.FAILURE, detail={"reason": e.code})
        raise
    if deleted["photos"] or deleted["albums"] or deleted["archives"]:
        audit.record(
            "library.purged",
            detail={k: deleted[k] for k in ("photos", "albums", "archives", "bytes", "refused")},
        )
    return jsonify(deleted)
