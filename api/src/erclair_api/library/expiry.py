"""Expiry of the library: an instance that sets `API_LIBRARY_EXPIRY_DAYS` keeps photos and albums that many days.

Nothing here runs by itself: a scheduled job calls `/api/library/expired` (routes/library.py) until nothing is left.

- The age of a photo counts from `created_at`, which Postgres sets when the worker stores it: never from the capture
  time, since a camera's clock may be wrong.
- An album goes once it is that old and its last photo is gone. The live one stays, even empty: the photographer's
  next photos would silently land in the camera roll.
- Photos go by batches: their rows are locked, their objects deleted, then the rows of those whose objects are all
  gone (the reverse of photos.py). What S3 refuses keeps its row, and the next call tries again: nobody is there to
  notice files left behind, and freeing storage is the whole point.
- The rows go last for another reason: the camera may be sending one of these photos again. The worker then waits for
  the batch and stores the photo anew; had the row gone first, it would keep a photo whose original was just deleted.
- Every .zip archive goes too, whatever its album: it takes as much room as the photos it copies, may hold expired ones,
  and is built again on request. Only those somebody may be downloading stay until the next time, unless their album
  just lost photos: they are never served again. Those somebody is waiting for are built with what is left.
"""

import logging
import time
import uuid
from collections.abc import Sequence, Set
from datetime import datetime, timedelta

from botocore.exceptions import BotoCoreError, ClientError
from flask import current_app
from sqlalchemy import delete, func, select, tuple_

from ..db import session_scope
from ..db.models import Album, AlbumArchive, ArchiveStatus, Photo, User
from ..errors import ApiError
from ..services import storage
from .photos import object_keys

log = logging.getLogger(__name__)

# One transaction and one S3 request (1000 keys) per batch: 5 objects per photo and 3 archives per album at most.
BATCH = 125
# What one call deletes, about.
PHOTOS_MAX = 500
ALBUMS_MAX = 100
# An archive built or downloaded since may be on its way to somebody.
ARCHIVE_IN_USE = timedelta(hours=1)
# Nothing new starts after that many seconds. What is under way takes two S3 requests at most, which give up after 10
# seconds each (integrations/storage.py): a call ends before the web server's 30 seconds.
BUDGET = 6.0


def expiry_days() -> int:
    """How long photos and albums are kept, 0 = forever."""
    return max(0, current_app.config["CFG"].library_expiry_days)


def _older(column, days: int):
    return column < func.now() - timedelta(days=days)


def _albums_done(days: int, *still_there) -> tuple:
    """Conditions for the albums to delete: old enough, not live, and without any photo matching `still_there`."""
    live = select(User.id).where(User.id == Album.user_id, User.live_album_id == Album.id)
    photos = select(Photo.id).where(Photo.user_id == Album.user_id, Photo.album_id == Album.id, *still_there)
    return _older(Album.created_at, days), ~live.exists(), ~photos.exists()


def count_expired() -> dict:
    """What is due for deletion now; `bytes` counts the originals. Nothing is touched.

    Without the archives: no one loses anything with them."""
    days = expiry_days()
    photos = size = albums = 0
    if days:
        with session_scope() as db:
            photos, size = db.execute(
                select(func.count(Photo.id), func.coalesce(func.sum(Photo.size_bytes), 0)).where(
                    _older(Photo.created_at, days)
                )
            ).one()
            # Their expired photos will be gone by then: only a recent one keeps an album.
            recent = ~_older(Photo.created_at, days)
            albums = db.scalar(select(func.count(Album.id)).where(*_albums_done(days, recent)))
    return {"expiry_days": days, "photos": photos, "albums": albums, "bytes": int(size)}


class _Run:
    """One call: what it deleted so far, and the photos, albums and archives S3 refused to delete (kept for later)."""

    def __init__(self, days: int):
        self.days = days
        self.photos = self.albums = self.archives = self.bytes = 0
        self.refused: set[uuid.UUID] = set()
        self.ends_at = time.monotonic() + BUDGET

    def late(self) -> bool:
        return time.monotonic() >= self.ends_at


def delete_expired() -> dict:
    """Delete some of it, oldest first. `remaining`: there may be more, call again.

    Only true when this call deleted something: a caller that repeats always ends."""
    run = _Run(expiry_days())
    more = failed = False
    if run.days:
        try:
            more = _delete_photos(run) or _delete_albums(run) or _delete_archives(run)
        except (BotoCoreError, ClientError) as e:  # the batch under way keeps its rows, those before are done
            log.error("expired objects not deleted: %s", type(e).__name__)
            more = failed = True
    progress = bool(run.photos or run.albums or run.archives)
    if not progress and (failed or run.refused):
        raise ApiError(502, "storage_backend", "The storage did not delete the files: call again later.")
    return {
        "photos": run.photos,
        "albums": run.albums,
        "archives": run.archives,
        "bytes": run.bytes,
        "refused": len(run.refused),
        "remaining": more and progress,
    }


# -- photos ----------------------------------------------------------------------------

Position = tuple[datetime, uuid.UUID]


def _delete_photos(run: _Run) -> bool:
    """True when the call stopped before the last one."""
    after: Position | None = None
    while True:
        after = _delete_batch(run, after)
        if after is None:
            return False
        if run.photos >= PHOTOS_MAX or run.late():
            return True


def _delete_batch(run: _Run, after: Position | None) -> Position | None:
    """Delete the oldest expired photos that come after this position, so that those S3 refuses never hold back the
    others. Returns the position of the last one, None when no photo is left."""
    with session_scope() as db:
        query = select(
            Photo.id,
            Photo.user_id,
            Photo.album_id,
            Photo.created_at,
            Photo.size_bytes,
            Photo.s3_key,
            Photo.thumb_key,
            Photo.web_key,
            Photo.sha256,
        ).where(_older(Photo.created_at, run.days))
        if after is not None:
            query = query.where(tuple_(Photo.created_at, Photo.id) > after)
        # Rows someone else is deleting are left to them: two runs at once share the work.
        photos = db.execute(
            query.order_by(Photo.created_at, Photo.id).limit(BATCH).with_for_update(skip_locked=True)
        ).all()
        if not photos:
            return None
        # These are waited for: nobody would come back for the one a download or the worker holds right now. In the
        # order everybody locks them (archives.py), so that no two wait for each other; the others who lock archives
        # lock no photo after them.
        archives = db.scalars(
            select(AlbumArchive)
            .where(AlbumArchive.album_id.in_({p.album_id for p in photos if p.album_id}))
            .order_by(AlbumArchive.album_id, AlbumArchive.kind)
            .with_for_update()
        ).all()

        keys = {p.id: object_keys(p.user_id, p.s3_key, p.thumb_key, p.web_key, p.sha256) for p in photos}
        refused = storage().try_delete(sorted(_files(archives).union(*keys.values())))
        gone = [p for p in photos if not keys[p.id] & refused]
        files = _forget_archives(db, archives, refused)
        db.execute(delete(Photo).where(Photo.id.in_([p.id for p in gone])))
    run.photos += len(gone)
    run.archives += files
    run.bytes += sum(p.size_bytes for p in gone)
    run.refused |= {p.id for p in photos if keys[p.id] & refused}
    run.refused |= {a.id for a in archives if a.s3_key in refused}
    return (photos[-1].created_at, photos[-1].id) if len(photos) == BATCH else None


def _files(archives: Sequence[AlbumArchive]) -> set[str]:
    return {a.s3_key for a in archives if a.s3_key}  # two archives of an album may share one


def _forget_archives(
    db, archives: Sequence[AlbumArchive], refused: set[str], shared: Set[str] = frozenset()
) -> int:
    """Their files are gone, but for those S3 refused, which a later call finds again, and the `shared` ones, left to
    the other archives that use them. Returns how many files."""
    files = _files(archives) - refused - shared
    for archive in archives:
        asked = archive.status in (ArchiveStatus.pending, ArchiveStatus.building)
        if asked:  # the worker drops what it was building, and starts again without the expired photos
            archive.status = ArchiveStatus.pending
            archive.done_files = 0
        if archive.s3_key in refused:
            continue
        if asked:
            archive.s3_key = archive.fingerprint = None
        else:
            db.delete(archive)
    return len(files)


# -- albums ----------------------------------------------------------------------------


def _albums_due(days: int, after: Position | None) -> list[Position]:
    """The oldest albums to delete that come after this position, like the photos of `_delete_batch`."""
    with session_scope() as db:
        query = select(Album.created_at, Album.id).where(*_albums_done(days))
        if after is not None:
            query = query.where(tuple_(Album.created_at, Album.id) > after)
        rows = db.execute(query.order_by(Album.created_at, Album.id).limit(ALBUMS_MAX))
        return [(created_at, album_id) for created_at, album_id in rows]


def _delete_albums(run: _Run) -> bool:
    """True when the call stopped before the last one."""
    after: Position | None = None
    while True:
        due = _albums_due(run.days, after)
        for after in due:
            if run.late():
                return True
            _delete_album(run, after[1])
        if len(due) < ALBUMS_MAX:
            return False
        if run.albums >= ALBUMS_MAX:
            return True


def _delete_album(run: _Run, album_id: uuid.UUID) -> None:
    with session_scope() as db:
        row = select(Album.id).where(Album.id == album_id).with_for_update(skip_locked=True)
        if db.scalar(row) is None:
            return
        # Checked again now that nobody else can change it: it may have gone live or received a photo meanwhile.
        owner = db.scalar(
            delete(Album).where(Album.id == album_id, *_albums_done(run.days)).returning(Album.user_id)
        )
        if owner is None:
            return
        # By folder, not by row: this also finds the files a crash of the worker left behind.
        files = storage().list_archives(str(owner), str(album_id))
        if storage().try_delete(files):
            db.rollback()
            run.refused.add(album_id)
            return
    run.albums += 1
    run.archives += len(files)


# -- archives of the albums that stay --------------------------------------------------


def _shared_files(db, archives: Sequence[AlbumArchive]) -> set[str]:
    """The files of these archives that others use too: the guests' and the JPEG one, often, hold the same photos.

    These archives are locked: the worker waits before it gives one of their files to another (archiver.py)."""
    others = select(AlbumArchive.s3_key).where(
        AlbumArchive.s3_key.in_(_files(archives)), AlbumArchive.id.not_in([a.id for a in archives])
    )
    return {key for key in db.scalars(others) if key}


def _delete_archives(run: _Run) -> bool:
    """True when the call stopped before the last one."""
    after: Position | None = None
    used_at = func.coalesce(AlbumArchive.downloaded_at, AlbumArchive.built_at, AlbumArchive.created_at)
    while not run.late():
        with session_scope() as db:
            query = select(AlbumArchive).where(
                AlbumArchive.s3_key.is_not(None),
                # The worker deletes the previous file of the others itself, once the new one is there.
                AlbumArchive.status.in_((ArchiveStatus.ready, ArchiveStatus.failed)),
                used_at < func.now() - ARCHIVE_IN_USE,
            )
            if after is not None:
                query = query.where(tuple_(AlbumArchive.created_at, AlbumArchive.id) > after)
            query = query.order_by(AlbumArchive.created_at, AlbumArchive.id).limit(BATCH)
            archives = db.scalars(query.with_for_update(skip_locked=True)).all()
            shared = _shared_files(db, archives)
            refused = storage().try_delete(sorted(_files(archives) - shared))
            files = _forget_archives(db, archives, refused, shared)
        run.archives += files
        run.refused |= {a.id for a in archives if a.s3_key in refused}
        if len(archives) < BATCH:
            return False
        after = (archives[-1].created_at, archives[-1].id)
    return True
