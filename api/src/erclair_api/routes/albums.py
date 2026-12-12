import uuid

from flask import Blueprint, g, jsonify

from ..auth.sessions import login_required
from ..library import albums, archives, photos, sharing
from ..observability import audit
from ..validation import parse
from .common import paging, signed_redirect
from .schemas import AlbumIn, AlbumRenameIn, LiveAlbumIn, PhotoIdsIn, ShareIn

bp = Blueprint("albums", __name__, url_prefix="/api/me")


@bp.get("/albums")
@login_required
def list_albums():
    return jsonify(albums.list_albums(g.user))


@bp.post("/albums")
@login_required
def create_album():
    data = parse(AlbumIn)
    return jsonify(albums.create_album(g.user, data.name, data.live)), 201


@bp.get("/albums/<album_ref>")
@login_required
def album(album_ref: str):
    """`album_ref` is an album id or `roll` (photos outside any album). Paged with `cursor`."""
    limit, cursor = paging(60)
    return jsonify(albums.album_page(g.user, album_ref, limit, cursor))


@bp.patch("/albums/<uuid:album_id>")
@login_required
def rename_album(album_id: uuid.UUID):
    return jsonify(albums.rename_album(g.user, album_id, parse(AlbumRenameIn).name))


@bp.delete("/albums/<uuid:album_id>")
@login_required
def delete_album(album_id: uuid.UUID):
    albums.delete_album(g.user, album_id)
    audit.record("album.deleted", detail={"album_id": str(album_id)})
    return "", 204


@bp.post("/photos/delete")
@login_required
def delete_photos():
    """Permanently delete photos (originals and derivatives). Ids the user does not own are ignored."""
    deleted = photos.delete_photos(g.user, parse(PhotoIdsIn).ids)
    audit.record("photos.deleted", detail={"count": deleted})
    return jsonify(deleted=deleted)


@bp.post("/albums/<uuid:album_id>/photos/add")
@login_required
def add_album_photos(album_id: uuid.UUID):
    """Move photos from the camera roll into an album. Photos already in an album are left alone."""
    added = albums.add_photos(g.user, album_id, parse(PhotoIdsIn).ids)
    audit.record("photos.added_to_album", detail={"count": added})
    return jsonify(added=added)


@bp.post("/albums/<uuid:album_id>/photos/remove")
@login_required
def remove_album_photos(album_id: uuid.UUID):
    """Take photos out of an album: they return to the camera roll, nothing is deleted."""
    removed = albums.remove_photos(g.user, album_id, parse(PhotoIdsIn).ids)
    audit.record("photos.removed_from_album", detail={"count": removed})
    return jsonify(removed=removed)


@bp.put("/live-album")
@login_required
def live_album():
    return jsonify(albums.set_live_album(g.user, parse(LiveAlbumIn).album_id))


@bp.put("/albums/<uuid:album_id>/share")
@login_required
def share_album(album_id: uuid.UUID):
    """Share the album at /a/<slug>, or change its address or password."""
    data = parse(ShareIn)
    fields = data.model_dump(include=data.model_fields_set)
    result = sharing.update_share(g.user, album_id, fields)
    audit.record("album.shared", detail={"album_id": str(album_id), "changed": sorted(fields)})
    return jsonify(result)


@bp.delete("/albums/<uuid:album_id>/share")
@login_required
def stop_sharing(album_id: uuid.UUID):
    sharing.stop_share(g.user, album_id)
    audit.record("album.unshared", detail={"album_id": str(album_id)})
    return "", 204


@bp.get("/albums/<uuid:album_id>/archives")
@login_required
def album_archives(album_id: uuid.UUID):
    """The album's .zip archives (JPEG, RAW): state, size, progress. The camera roll has none."""
    return jsonify(archives.owner_archives(g.user, album_id))


@bp.post("/albums/<uuid:album_id>/archives/<any(jpeg, raw):kind>")
@login_required
def request_album_archive(album_id: uuid.UUID, kind: str):
    """Prepare the archive (again, when stale or deleted); a no-op while it is up to date or on its way."""
    return jsonify(archives.request_archive(g.user, album_id, kind)), 202


@bp.get("/albums/<uuid:album_id>/archives/<any(jpeg, raw):kind>/download")
@login_required
def download_album_archive(album_id: uuid.UUID, kind: str):
    """302 to a signed S3 URL of the ready archive (409 `archive_not_ready` before)."""
    key, name = archives.owner_download(g.user, album_id, kind)
    audit.record("album.downloaded", detail={"album_id": str(album_id), "kind": kind})
    return signed_redirect(key, name, inline=False)
