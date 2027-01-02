"""The archive builder: turns `pending` rows of `album_archives` (written by the API) into .zip files in the library.

Runs next to the ingest loop, in its own thread with its own database connection and S3 client, so a 20 GB RAW
archive never holds back photos arriving from a camera. One worker replica, so one builder: claims need no lock
between builders, and a row left `building` by a crash is taken again on start.

For each request (once `not_before` has passed and none of the album's photos is still `processing`):
  1. read the album's photos, keep those of the kind (content.py), compute the fingerprint
  2. another ready archive of the album with the same content (the guests' and the JPEG one, often) lends its file;
     otherwise stream the files into library/<user_id>/archives/<album_id>/<fingerprint>.zip (multipart)
  3. mark the row ready; delete the file it held before, unless another row still uses it

Archives unused for `WORKER_ARCHIVE_RETENTION_DAYS` (since their last download, else their build) are deleted, row
and file: the API builds them again on request. 0 keeps them.
"""

import contextlib
import logging
import time
from collections.abc import Callable
from zoneinfo import ZoneInfo

import psycopg

from ..observability import metrics
from ..settings import Settings
from . import content
from .zipstream import MultipartUpload, part_size_for, write_zip

log = logging.getLogger("erclair_worker")

POLL_SECONDS = 5
EXPIRE_EVERY_SECONDS = 600
PROGRESS_EVERY_SECONDS = 2


class Stopped(Exception):
    """The worker is shutting down in the middle of a build."""


def archive_key(user_id: str, album_id: str, fingerprint: str) -> str:
    """Content-addressed: two archives of an album holding the same files share one object."""
    return f"library/{user_id}/archives/{album_id}/{fingerprint}.zip"


class Archiver:
    def __init__(
        self,
        settings: Settings,
        s3,
        connect: Callable[[], psycopg.Connection],
        camera_tz: Callable[[], ZoneInfo],
    ):
        self.cfg = settings
        self.s3 = s3
        self.connect = connect
        self.db: psycopg.Connection | None = None
        self.camera_tz = camera_tz  # zip dates are local times
        self.running = True
        self.expired_at: float | None = None

    @property
    def conn(self) -> psycopg.Connection:
        if self.db is None:
            self.db = self.connect()
        return self.db

    # -- the loop --------------------------------------------------------------
    def run(self) -> None:
        log.info(
            "archive builder started (retention %s days)", self.cfg.archive_retention_days or "unlimited"
        )
        recovered = False
        while self.running:
            worked = False
            try:
                if not recovered:
                    self.recover()
                    recovered = True
                self.expire()
                worked = self.build_next()
            except psycopg.OperationalError:
                metrics.ERRORS.labels("database").inc()
                log.exception("archive builder lost the database, reconnecting")
                self.close()
            except psycopg.Error:
                metrics.ERRORS.labels("archive").inc()
                log.exception("archive builder could not read album_archives (is the API migrated?)")
            except Exception:
                metrics.ERRORS.labels("archive").inc()
                log.exception("archive builder failed")
            if not worked:
                self._sleep(POLL_SECONDS)
        self.close()

    def _sleep(self, seconds: float) -> None:
        end = time.monotonic() + seconds
        while self.running and time.monotonic() < end:
            time.sleep(min(0.5, end - time.monotonic()))

    def close(self) -> None:
        if self.db is not None:
            with contextlib.suppress(Exception):
                self.db.close()
        self.db = None

    def recover(self) -> None:
        """Builds cut short by a crash or a restart start again (one builder: nothing else holds them)."""
        self.conn.execute("UPDATE album_archives SET status = 'pending' WHERE status = 'building'", ())

    # -- retention -------------------------------------------------------------
    def expire(self, force: bool = False) -> int:
        """Delete archives unused for the retention period, at most every 10 minutes. Returns how many."""
        days = self.cfg.archive_retention_days
        now = time.monotonic()
        if days <= 0 or (
            not force and self.expired_at is not None and now - self.expired_at < EXPIRE_EVERY_SECONDS
        ):
            return 0
        self.expired_at = now
        rows = self.conn.execute(
            """
            DELETE FROM album_archives
            WHERE status IN ('ready', 'failed')
              AND COALESCE(downloaded_at, built_at, created_at) < now() - make_interval(days => %s)
            RETURNING s3_key
            """,
            (days,),
        ).fetchall()
        for (key,) in rows:
            self.forget(key)
        if rows:
            metrics.ARCHIVES_EXPIRED.inc(len(rows))
            log.info("deleted %d archives unused for %d days", len(rows), days)
        return len(rows)

    def forget(self, key: str | None) -> None:
        """Delete an archive file no row uses any more."""
        if not key:
            return
        used = self.conn.execute("SELECT 1 FROM album_archives WHERE s3_key = %s LIMIT 1", (key,)).fetchone()
        if used is None:
            with contextlib.suppress(self.s3.exceptions.NoSuchKey):
                self.s3.delete_object(Bucket=self.cfg.library_bucket, Key=key)

    # -- one build -------------------------------------------------------------
    def claim(self) -> tuple | None:
        """The oldest request whose time has come and whose album has no photo still being processed."""
        return self.conn.execute(
            """
            UPDATE album_archives SET status = 'building', done_files = 0
            WHERE id = (
                SELECT a.id FROM album_archives a
                WHERE a.status = 'pending' AND a.not_before <= now()
                  AND NOT EXISTS (
                      SELECT 1 FROM photos p WHERE p.album_id = a.album_id AND p.status = 'processing'
                  )
                ORDER BY a.not_before
                LIMIT 1
                FOR UPDATE SKIP LOCKED
            )
            RETURNING id, album_id, user_id, kind, s3_key
            """,
            (),
        ).fetchone()

    def photos(self, album_id: str, user_id: str) -> list[content.Photo]:
        rows = self.conn.execute(
            """
            SELECT sha256, format, original_name, s3_key, thumb_key, web_key, sort_at, size_bytes
            FROM photos WHERE album_id = %s AND user_id = %s
            ORDER BY sort_at, id
            """,
            (album_id, user_id),
        ).fetchall()
        return [content.Photo(r[0], str(r[1]), r[2], r[3], r[4], r[5], r[6], r[7]) for r in rows]

    def build_next(self) -> bool:
        """Build one requested archive. False when none is waiting."""
        claimed = self.claim()
        if claimed is None:
            return False
        archive_id, album_id, user_id, kind, previous = (str(v) if v is not None else None for v in claimed)
        assert archive_id and album_id and user_id and kind
        started = time.perf_counter()
        result = "failed"
        try:
            result = self._build(archive_id, album_id, user_id, kind, previous)
        except Stopped:
            result = "stopped"
            self.conn.execute(
                "UPDATE album_archives SET status = 'pending' WHERE id = %s AND status = 'building'",
                (archive_id,),
            )
            log.info("archive %s interrupted by shutdown, will start again", archive_id)
        except psycopg.OperationalError:
            raise  # the row stays `building`: `recover` takes it again
        except Exception:
            log.exception("could not build archive %s (%s)", archive_id, kind)
            self.conn.execute(
                "UPDATE album_archives SET status = 'failed' WHERE id = %s AND status = 'building'",
                (archive_id,),
            )
        metrics.ARCHIVES.labels(kind, result).inc()
        if result in ("built", "reused"):
            metrics.ARCHIVE_DURATION.labels(kind).observe(time.perf_counter() - started)
        return True

    def _build(self, archive_id: str, album_id: str, user_id: str, kind: str, previous: str | None) -> str:
        """Returns built, reused or discarded (the request vanished meanwhile: album deleted)."""
        photos = self.photos(album_id, user_id)
        files = content.entries(kind, photos)
        if not files:
            raise ValueError("nothing to archive")
        fingerprint = content.fingerprint(content.content(kind, photos))
        key = archive_key(user_id, album_id, fingerprint)
        with self.conn.transaction():
            size, result = self._twin_size(archive_id, album_id, key), "reused"
            done = size is not None and self._ready(archive_id, fingerprint, key, size, len(files))
        if size is None:
            size, result = self._write(archive_id, key, files, sum(p.size_bytes for p in photos)), "built"
            metrics.ARCHIVE_BYTES.labels(kind).inc(size)
            done = self._ready(archive_id, fingerprint, key, size, len(files))
        if not done:  # the album was deleted while its archive was being built
            self.forget(key)
            return "discarded"
        if previous != key:
            self.forget(previous)
        log.info("archive %s (%s): %d files, %d bytes, %s", archive_id, kind, len(files), size, result)
        return result

    def _twin_size(self, archive_id: str, album_id: str, key: str) -> int | None:
        """The size of this file when another ready archive of the album holds it.

        Both rows stay locked until the end of the transaction: the API's expiry deletes a file, then its row, unless
        another row uses it. If it is at it, wait: the twin is gone afterwards. Locked by kind, like everywhere (the
        API's library/archives.py), or each could wait for the other."""
        rows = self.conn.execute(
            """
            SELECT id, size_bytes FROM album_archives
            WHERE album_id = %s AND (id = %s OR (status = 'ready' AND s3_key = %s))
            ORDER BY kind FOR UPDATE
            """,
            (album_id, archive_id, key),
        ).fetchall()
        return next((int(size) for row_id, size in rows if str(row_id) != archive_id), None)

    def _ready(self, archive_id: str, fingerprint: str, key: str, size: int, count: int) -> bool:
        """False when nobody waits for this archive any more."""
        row = self.conn.execute(
            """
            UPDATE album_archives SET status = 'ready', fingerprint = %s, s3_key = %s, size_bytes = %s,
                file_count = %s, done_files = %s, built_at = now(), downloaded_at = NULL
            WHERE id = %s AND status = 'building'
            RETURNING id
            """,
            (fingerprint, key, size, count, count, archive_id),
        ).fetchone()
        return row is not None

    def _write(self, archive_id: str, key: str, files: list[content.Entry], expected: int) -> int:
        self.conn.execute(
            "UPDATE album_archives SET file_count = %s, done_files = 0 WHERE id = %s",
            (len(files), archive_id),
        )
        upload = MultipartUpload(self.s3, self.cfg.library_bucket, key, part_size_for(expected))
        reported = time.monotonic()

        def progress(done: int) -> None:
            nonlocal reported
            if not self.running:
                raise Stopped
            if time.monotonic() - reported >= PROGRESS_EVERY_SECONDS:
                reported = time.monotonic()
                self.conn.execute(
                    "UPDATE album_archives SET done_files = %s WHERE id = %s", (done, archive_id)
                )

        try:
            write_zip(upload, files, self.read, self.camera_tz(), progress)
            return upload.complete()
        except BaseException:
            with contextlib.suppress(Exception):
                upload.abort()
            raise

    def read(self, key: str):
        obj = self.s3.get_object(Bucket=self.cfg.library_bucket, Key=key)
        return obj["ContentLength"], obj["Body"].iter_chunks(1024 * 1024)
