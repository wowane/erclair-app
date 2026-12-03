import uuid

from flask import Blueprint, Response, g, request

from ..auth.sessions import login_required
from ..db import session_scope
from ..db.models import Photo, PhotoFormat, Role
from ..errors import ApiError
from ..services import storage
from .common import signed_redirect

bp = Blueprint("photos", __name__, url_prefix="/api/photos")


def _owned(photo_id: uuid.UUID) -> Photo:
    with session_scope() as db:
        photo = db.get(Photo, photo_id)
    if photo is None or (photo.user_id != g.user.id and g.user.role != Role.admin):
        raise ApiError(404, "not_found", "Photo not found.")
    return photo


@bp.get("/<uuid:photo_id>/file")
@login_required
def file(photo_id: uuid.UUID):
    """302 to a short-lived signed S3 URL of the stored file. Owner or admin only."""
    photo = _owned(photo_id)
    return signed_redirect(photo.s3_key, photo.original_name, inline=request.args.get("download") is None)


@bp.get("/<uuid:photo_id>/original")
@login_required
def original(photo_id: uuid.UUID):
    """The stored file itself, streamed by the API (same origin as the app).

    `/file` redirects to S3, which the browser cannot read from script without CORS on the bucket;
    this one lets the app hand the file to the phone's share sheet ("Save to Photos").
    """
    photo = _owned(photo_id)
    chunks, size, content_type = storage().open(photo.s3_key)
    response = Response(chunks, content_type=content_type)
    response.headers["Content-Length"] = str(size)
    response.headers["Cache-Control"] = "private, no-store"
    return response


def _derivative(photo: Photo, key: str | None, suffix: str):
    """302 to a derivative; while it is missing, a JPEG falls back to its stored file."""
    if key is not None:
        return signed_redirect(key, f"{photo.stem}-{suffix}.jpg", inline=True)
    if photo.format == PhotoFormat.jpeg:
        return signed_redirect(photo.s3_key, photo.original_name, inline=True)
    raise ApiError(404, "not_found", "No preview for this photo yet.")


@bp.get("/<uuid:photo_id>/thumb")
@login_required
def thumb(photo_id: uuid.UUID):
    """Gallery thumbnail (800 px)."""
    photo = _owned(photo_id)
    return _derivative(photo, photo.thumb_key, "thumb")


@bp.get("/<uuid:photo_id>/web")
@login_required
def web(photo_id: uuid.UUID):
    """Viewer size (1600 px); the thumbnail stands in until it exists."""
    photo = _owned(photo_id)
    return _derivative(photo, photo.web_key or photo.thumb_key, "web")
