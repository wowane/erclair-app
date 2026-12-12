"""Shared albums, for guests: no login, only the album's link (and its password, if any)."""

import uuid
from datetime import timedelta

from flask import Blueprint, Response, current_app, jsonify, request

from ..db.models import Photo, PhotoFormat
from ..errors import ApiError
from ..library import sharing
from ..observability import audit
from ..services import storage
from ..validation import parse
from .common import paging, signed_redirect
from .schemas import UnlockIn

bp = Blueprint("public", __name__, url_prefix="/api/public/albums")


@bp.get("/<slug>")
def album(slug: str):
    return jsonify(sharing.public_album(slug))


@bp.get("/<slug>/photos")
def photos(slug: str):
    limit, cursor = paging(60)
    return jsonify(sharing.public_page(slug, limit, cursor))


@bp.post("/<slug>/unlock")
def unlock(slug: str):
    try:
        name, token = sharing.unlock(slug, parse(UnlockIn).password)
    except ApiError as e:
        audit.record(
            "share.unlock_failed",
            outcome=audit.FAILURE,
            actor=None,
            detail={"slug": slug[:64], "reason": e.code},
        )
        raise
    response = jsonify(ok=True)
    response.set_cookie(
        name,
        token,
        max_age=timedelta(days=sharing.ACCESS_DAYS),
        httponly=True,
        samesite="Lax",
        secure=current_app.config["CFG"].cookie_secure,
        path="/",
    )
    return response


@bp.get("/<slug>/archive")
def archive(slug: str):
    """The guests' .zip (JPEG originals, web size of RAW-only shots): its state, `null` when the album is empty."""
    return jsonify(sharing.public_archive(slug))


@bp.post("/<slug>/archive")
def request_archive(slug: str):
    """Ask for the guests' .zip; a no-op while it is up to date or being prepared."""
    return jsonify(sharing.request_public_archive(slug)), 202


@bp.get("/<slug>/archive/download")
def download_archive(slug: str):
    """302 to a signed S3 URL of the guests' .zip, once ready (409 `archive_not_ready` before)."""
    key, name = sharing.public_archive_download(slug)
    return signed_redirect(key, name, inline=False)


@bp.get("/<slug>/photos/<uuid:photo_id>/<any(thumb, web):size>")
def photo(slug: str, photo_id: uuid.UUID, size: str):
    """Derivatives (no metadata). `?download=1` saves the web size as a file."""
    p = sharing.public_photo(slug, photo_id)
    key = p.thumb_key if size == "thumb" else (p.web_key or p.thumb_key)
    assert key is not None  # `_viewable` only lists photos with a thumbnail
    return signed_redirect(key, p.stem + ".jpg", inline=request.args.get("download") is None)


def _jpeg_original(slug: str, photo_id: uuid.UUID) -> Photo:
    """The photo, only when its stored file is a JPEG: guests never get a RAW (they keep the web size)."""
    p = sharing.public_photo(slug, photo_id)
    if p.format != PhotoFormat.jpeg:
        raise ApiError(404, "not_found", "Photo not found.")
    return p


@bp.get("/<slug>/photos/<uuid:photo_id>/file")
def file(slug: str, photo_id: uuid.UUID):
    """302 to a signed S3 URL of the stored JPEG (never a RAW). `?download=1` saves it."""
    p = _jpeg_original(slug, photo_id)
    return signed_redirect(p.s3_key, p.original_name, inline=request.args.get("download") is None)


@bp.get("/<slug>/photos/<uuid:photo_id>/original")
def original(slug: str, photo_id: uuid.UUID):
    """The stored JPEG streamed by the API (same origin), for the phone's share sheet. Never a RAW."""
    p = _jpeg_original(slug, photo_id)
    chunks, size, content_type = storage().open(p.s3_key)
    response = Response(chunks, content_type=content_type)
    response.headers["Content-Length"] = str(size)
    response.headers["Cache-Control"] = "private, no-store"
    return response
