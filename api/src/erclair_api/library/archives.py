"""Albums as .zip archives: every JPEG, every RAW, or what guests may take, in one download.

- The API only asks for an archive (`album_archives` row, `pending`); the worker builds it into the library bucket
  (nothing proxies image bytes) and the browser gets it through a signed URL, like a photo.
- Asked for when a live album stops (after `LIVE_SETTLE`, for the photos still on their way), and on demand: an album
  that never went live, or an archive deleted after `WORKER_ARCHIVE_RETENTION_DAYS` without download or by the expiry
  (expiry.py), is built when someone asks. An archive is a cache: deleting it loses nothing.
- Its content is described by lines `<sha256>:<source>` (`content`), whose sha256 is the archive's fingerprint: the
  worker computes the same (shared test vector). A ready archive whose fingerprint no longer matches the album is
  *stale*: never served, built again on request.
- Asking again for an archive that is up to date, or already on its way, does nothing: a guest cannot make the worker
  build more than once per change of the album.
- Two archives of an album with the same content share one file: whoever deletes an archive leaves a file another one
  still uses. Whoever locks several rows does it by album, then kind, or two could wait for each other.
- Guests never get a RAW: their archive holds the JPEG originals and the web size of the RAW-only shots (a RAW whose
  JPEG twin, same name, is in the album adds nothing). The camera roll has no archive.
"""

import hashlib
import uuid
from collections.abc import Iterable
from datetime import timedelta
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from ..db import session_scope
from ..db.models import Album, AlbumArchive, ArchiveKind, ArchiveStatus, Photo, PhotoFormat, User
from ..errors import ApiError
from . import albums  # albums asks for archives when a live album stops: a module import breaks the cycle

# Photos uploaded just before a live album stops may still be on their way (transfer, ingest).
LIVE_SETTLE = timedelta(minutes=2)
OWNER_KINDS = (ArchiveKind.jpeg, ArchiveKind.raw)
ORIGINAL, WEB = "original", "web"


class ArchivedPhoto(Protocol):
    sha256: str
    format: PhotoFormat
    original_name: str
    thumb_key: str | None
    size_bytes: int


def _stem(name: str) -> str:
    return name.rsplit(".", 1)[0].lower()


def selection(kind: ArchiveKind, photos: Iterable[ArchivedPhoto]) -> list[tuple[ArchivedPhoto, str]]:
    """The photos an archive of `kind` holds, each with the file it takes from them (`original` or `web`)."""
    photos = list(photos)
    if kind == ArchiveKind.jpeg:
        return [(p, ORIGINAL) for p in photos if p.format == PhotoFormat.jpeg]
    if kind == ArchiveKind.raw:
        return [(p, ORIGINAL) for p in photos if p.format == PhotoFormat.raw]
    # Guests: the photos they can see (thumbnail built); a RAW only when no JPEG of the same name is there.
    viewable = [p for p in photos if p.thumb_key is not None]
    jpegs = {_stem(p.original_name) for p in viewable if p.format == PhotoFormat.jpeg}
    return [
        (p, ORIGINAL) if p.format == PhotoFormat.jpeg else (p, WEB)
        for p in viewable
        if p.format == PhotoFormat.jpeg or _stem(p.original_name) not in jpegs
    ]


def content(kind: ArchiveKind, photos: Iterable[ArchivedPhoto]) -> list[str]:
    """What an archive holds, as sorted `<sha256>:<source>` lines (the worker writes the same)."""
    return sorted(f"{p.sha256}:{source}" for p, source in selection(kind, photos))


def fingerprint(lines: list[str]) -> str:
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def _view(kind: ArchiveKind, row: AlbumArchive | None, photos: list[Photo]) -> dict | None:
    """What the download menu shows for `kind`; None when the album has nothing of that kind."""
    chosen = selection(kind, photos)
    if not chosen:
        return None
    current = fingerprint(content(kind, photos))
    if row is None:
        state = "none"
    elif row.status in (ArchiveStatus.pending, ArchiveStatus.building):
        state = "preparing"
    elif row.status == ArchiveStatus.failed:
        state = "failed"
    else:
        state = "ready" if row.fingerprint == current else "stale"
    building = row is not None and row.status == ArchiveStatus.building
    return {
        "kind": kind.value,
        "state": state,
        "count": len(chosen),
        # Originals only: the web size of a RAW is not known before the build (and much smaller).
        "estimated_bytes": sum(p.size_bytes for p, source in chosen if source == ORIGINAL),
        "size_bytes": row.size_bytes if state == "ready" and row else None,
        "built_at": row.built_at.isoformat() if state == "ready" and row and row.built_at else None,
        "progress": {"done": row.done_files, "total": row.file_count} if building and row else None,
    }


def _photos(db, album: Album) -> list[Photo]:
    return list(db.scalars(select(Photo).where(Photo.user_id == album.user_id, Photo.album_id == album.id)))


def _row(db, album: Album, kind: ArchiveKind, lock: bool = False) -> AlbumArchive | None:
    query = select(AlbumArchive).where(AlbumArchive.album_id == album.id, AlbumArchive.kind == kind)
    return db.scalar(query.with_for_update() if lock else query)


def _request(
    db, album: Album, kind: ArchiveKind, photos: list[Photo], delay: timedelta = timedelta()
) -> bool:
    """Ask the worker for this archive unless it is up to date or on its way. False when there is nothing to put
    in it."""
    lines = content(kind, photos)
    if not lines:
        return False
    db.execute(
        insert(AlbumArchive)
        .values(
            id=uuid.uuid4(),
            album_id=album.id,
            user_id=album.user_id,
            kind=kind,
            not_before=func.now() + delay,
        )
        .on_conflict_do_nothing(constraint="album_archives_album_kind_key")
    )
    row = _row(db, album, kind, lock=True)
    assert row is not None
    if row.status in (ArchiveStatus.pending, ArchiveStatus.building):
        return True  # just inserted, or on its way
    if row.status == ArchiveStatus.ready and row.fingerprint == fingerprint(lines):
        return True
    row.status = ArchiveStatus.pending
    row.not_before = func.now() + delay
    row.done_files = 0
    return True


def _download(db, album: Album, kind: ArchiveKind) -> str:
    """The key of the archive, when ready and up to date; counts as a use for the retention."""
    row = _row(db, album, kind, lock=True)
    view = _view(kind, row, _photos(db, album))
    if row is None or view is None or view["state"] != "ready":
        raise ApiError(409, "archive_not_ready", "This archive is not ready yet.")
    assert row.s3_key is not None
    row.downloaded_at = func.now()
    return row.s3_key


def archive_name(album_name: str, kind: ArchiveKind) -> str:
    """The file name the browser saves: the album's name, and the format for the photographer's archives."""
    suffix = {ArchiveKind.jpeg: " - JPEG", ArchiveKind.raw: " - RAW"}.get(kind, "")
    return f"{album_name.strip()}{suffix}.zip"


# -- the photographer ------------------------------------------------------------------


def _owner_kind(kind: str) -> ArchiveKind:
    if kind not in OWNER_KINDS:
        raise ApiError(404, "not_found", "Archive not found.")
    return ArchiveKind(kind)


def owner_archives(user: User, album_id: uuid.UUID) -> dict:
    """The album's JPEG and RAW archives (the kinds it has photos of)."""
    with session_scope() as db:
        album = albums.album_or_404(db, user, album_id)
        photos = _photos(db, album)
        rows = {r.kind: r for r in db.scalars(select(AlbumArchive).where(AlbumArchive.album_id == album.id))}
        views = (_view(kind, rows.get(kind), photos) for kind in OWNER_KINDS)
        return {"archives": [v for v in views if v is not None]}


def request_archive(user: User, album_id: uuid.UUID, kind: str) -> dict:
    archive_kind = _owner_kind(kind)
    with session_scope() as db:
        album = albums.album_or_404(db, user, album_id)
        if not _request(db, album, archive_kind, _photos(db, album)):
            raise ApiError(409, "archive_empty", "This album has no photo of this format.")
    return owner_archives(user, album_id)


def owner_download(user: User, album_id: uuid.UUID, kind: str) -> tuple[str, str]:
    """(S3 key, file name) of a ready archive."""
    archive_kind = _owner_kind(kind)
    with session_scope() as db:
        album = albums.album_or_404(db, user, album_id)
        return _download(db, album, archive_kind), archive_name(album.name, archive_kind)


def after_live(db, user: User, album_id: uuid.UUID) -> None:
    """A live album stopped: prepare its archives (the guests' one too when shared), once the last photos are in."""
    album = db.get(Album, album_id)
    if album is None or album.user_id != user.id:
        return
    photos = _photos(db, album)
    kinds = (*OWNER_KINDS, ArchiveKind.guest) if album.share_slug else OWNER_KINDS
    for kind in kinds:
        _request(db, album, kind, photos, LIVE_SETTLE)


# -- guests ----------------------------------------------------------------------------


def guest_archive(db, album: Album) -> dict | None:
    """The guests' archive of an unlocked shared album, if it has anything to hold."""
    return _view(ArchiveKind.guest, _row(db, album, ArchiveKind.guest), _photos(db, album))


def request_guest_archive(db, album: Album) -> dict | None:
    photos = _photos(db, album)
    if not _request(db, album, ArchiveKind.guest, photos):
        raise ApiError(409, "archive_empty", "This album has no photo yet.")
    db.flush()
    return _view(ArchiveKind.guest, _row(db, album, ArchiveKind.guest), photos)


def guest_download(db, album: Album) -> tuple[str, str]:
    return _download(db, album, ArchiveKind.guest), archive_name(album.name, ArchiveKind.guest)
