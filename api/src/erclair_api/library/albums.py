"""Albums and the camera roll.

Each photographer may mark one album as *live*: the worker files every new photo into it
(`users.live_album_id`). With no live album, photos land in the camera roll ("Pellicule"),
which is simply the photos whose `album_id` is NULL. Deleting an album never deletes photos:
they go back to the camera roll (FK ON DELETE SET NULL).
"""

import logging
import uuid
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import distinct_on

from ..db import pagination, session_scope
from ..db.models import Album, Photo, User
from ..errors import ApiError
from ..serializers import serialize_photo
from ..services import storage
from . import archives

log = logging.getLogger(__name__)

ROLL = "roll"
PAGE_MAX = 200


def encode_cursor(photo: Photo) -> str:
    """Opaque position after `photo` in gallery order (sort_at DESC, id DESC)."""
    return pagination.encode_cursor(photo.sort_at, photo.id)


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    return pagination.decode_cursor(cursor, uuid.UUID)


def photo_page(db, scope: tuple, limit: int, cursor: str | None) -> tuple[list[Photo], str | None]:
    """One page of the photos matching `scope`, newest capture first, and the cursor of the next page."""
    query = select(Photo).where(*scope)
    if cursor:
        sort_at, photo_id = decode_cursor(cursor)
        query = query.where(pagination.older_than(Photo.sort_at, Photo.id, sort_at, photo_id))
    rows = db.scalars(query.order_by(Photo.sort_at.desc(), Photo.id.desc()).limit(limit + 1)).all()
    photos, more = pagination.split_page(rows, limit)
    return photos, encode_cursor(photos[-1]) if more else None


def share_view(album: Album) -> dict | None:
    """The album's public link, if shared (see sharing.py)."""
    if album.share_slug is None:
        return None
    return {"slug": album.share_slug, "protected": album.share_password_hash is not None}


def album_or_404(db, user: User, album_id: uuid.UUID) -> Album:
    album = db.get(Album, album_id)
    if album is None or album.user_id != user.id:
        raise ApiError(404, "not_found", "Album not found.")
    return album


def add_photos(user: User, album_id: uuid.UUID, ids: list[uuid.UUID]) -> int:
    """Move photos from the camera roll into an album.

    Ids the user does not own, or that are already in an album, are ignored. Returns how many moved.
    """
    with session_scope() as db:
        album_or_404(db, user, album_id)
        result = db.execute(
            update(Photo)
            .where(Photo.user_id == user.id, Photo.album_id.is_(None), Photo.id.in_(set(ids)))
            .values(album_id=album_id)
        )
        return result.rowcount


def remove_photos(user: User, album_id: uuid.UUID, ids: list[uuid.UUID]) -> int:
    """Take photos out of an album: they go back to the camera roll, nothing is deleted.

    Ids the user does not own, or that are not in this album, are ignored. Returns how many moved.
    """
    with session_scope() as db:
        album_or_404(db, user, album_id)
        result = db.execute(
            update(Photo)
            .where(Photo.user_id == user.id, Photo.album_id == album_id, Photo.id.in_(set(ids)))
            .values(album_id=None)
        )
        return result.rowcount


def _live_album_id(db, user: User) -> uuid.UUID | None:
    return db.scalar(select(User.live_album_id).where(User.id == user.id))


def _summaries(db, user: User) -> dict:
    """Per album_id (None = roll): photo count, last photo time and cover photo."""
    stats = {
        album_id: {"count": count, "last_at": last.isoformat() if last else None, "cover": None}
        for album_id, count, last in db.execute(
            select(Photo.album_id, func.count(Photo.id), func.max(Photo.created_at))
            .where(Photo.user_id == user.id)
            .group_by(Photo.album_id)
        )
    }
    covers = db.scalars(
        select(Photo)
        .ext(distinct_on(Photo.album_id))
        .where(Photo.user_id == user.id)
        .order_by(Photo.album_id, Photo.created_at.desc())
    )
    for photo in covers:
        stats[photo.album_id]["cover"] = serialize_photo(photo)
    return stats


def _serialize(album: Album, live_id, summary: dict | None) -> dict:
    summary = summary or {"count": 0, "last_at": None, "cover": None}
    return {
        "id": str(album.id),
        "name": album.name,
        "live": album.id == live_id,
        "share": share_view(album),
        "created_at": album.created_at.isoformat() if album.created_at else None,
        **summary,
    }


def _roll(summary: dict | None) -> dict:
    return {"id": ROLL, "name": None, **(summary or {"count": 0, "last_at": None, "cover": None})}


def list_albums(user: User) -> dict:
    with session_scope() as db:
        live_id = _live_album_id(db, user)
        stats = _summaries(db, user)
        albums = db.scalars(
            select(Album).where(Album.user_id == user.id).order_by(Album.created_at.desc())
        ).all()
        return {
            "live_album_id": str(live_id) if live_id else None,
            "roll": _roll(stats.get(None)),
            "albums": [_serialize(a, live_id, stats.get(a.id)) for a in albums],
        }


def album_page(user: User, album_ref: str, limit: int, cursor: str | None = None) -> dict:
    """One page of an album (or the roll), newest capture first; `next_cursor` fetches the next one."""
    limit = pagination.page_limit(limit, PAGE_MAX)
    with session_scope() as db:
        live_id = _live_album_id(db, user)
        if album_ref == ROLL:
            album, where = None, Photo.album_id.is_(None)
        else:
            try:
                album_id = uuid.UUID(album_ref)
            except ValueError:
                raise ApiError(404, "not_found", "Album not found.") from None
            album = album_or_404(db, user, album_id)
            where = Photo.album_id == album.id
        scope = (Photo.user_id == user.id, where)
        total, last = db.execute(select(func.count(Photo.id), func.max(Photo.created_at)).where(*scope)).one()
        photos, next_cursor = photo_page(db, scope, limit, cursor)
        summary = {"count": total, "last_at": last.isoformat() if last else None, "cover": None}
        return {
            "album": _serialize(album, live_id, summary) if album else _roll(summary),
            "live_album_id": str(live_id) if live_id else None,
            "photos": [serialize_photo(p) for p in photos],
            "next_cursor": next_cursor,
        }


def create_album(user: User, name: str, live: bool) -> dict:
    with session_scope() as db:
        album = Album(user_id=user.id, name=name.strip())
        db.add(album)
        db.flush()
        if live:
            me = db.get_one(User, user.id)
            previous, me.live_album_id = me.live_album_id, album.id
            if previous is not None:  # the album live until now stops: its archives get prepared
                archives.after_live(db, user, previous)
        db.flush()
        db.refresh(album)
        return _serialize(album, album.id if live else _live_album_id(db, user), None)


def rename_album(user: User, album_id: uuid.UUID, name: str) -> dict:
    with session_scope() as db:
        album = album_or_404(db, user, album_id)
        album.name = name.strip()
        db.flush()
        return {"id": str(album.id), "name": album.name}


def delete_album(user: User, album_id: uuid.UUID) -> None:
    """Delete the album (its photos go back to the camera roll) and its archives."""
    with session_scope() as db:
        db.delete(album_or_404(db, user, album_id))
    try:
        storage().delete_album_archives(str(user.id), str(album_id))
    except Exception:
        log.exception("album %s deleted, but its archives could not be removed", album_id)


def set_live_album(user: User, album_id: uuid.UUID | None) -> dict:
    """Start (album id) or stop (None) the live album; new photos go to the camera roll when stopped.

    The album that stops being live (stopped, or replaced by another) gets its archives prepared."""
    with session_scope() as db:
        if album_id is not None:
            album_or_404(db, user, album_id)
        me = db.get_one(User, user.id)
        previous = me.live_album_id
        me.live_album_id = album_id
        if previous is not None and previous != album_id:
            archives.after_live(db, user, previous)
        return {"live_album_id": str(album_id) if album_id else None}


def live_album(user: User) -> dict | None:
    """Where new photos go right now (shown on the space page)."""
    with session_scope() as db:
        live_id = _live_album_id(db, user)
        if live_id is None:
            return None
        album = db.get(Album, live_id)
        return {"id": str(album.id), "name": album.name} if album else None
