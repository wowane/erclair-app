"""Ingest worker.

Loop:
  1. resume the files claimed earlier, then list ingest/<ftp_username>/… through SFTPGo (see ingest_area.py)
  2. claim each settled file (moved to processing/); skip formats left out of WORKER_IMPORT_EXTENSIONS (logged, not
     downloaded), otherwise download it, sha256 + size + magic bytes check
  3. store to s3://<library bucket>/library/<user_id>/originals/<sha[:2]>/<sha>.<ext>  (keyed by the upload's sha =>
     idempotent)
     JPEGs above the photographer's import limits are resized / recompressed first, metadata kept
     (see media/jpeg_fit.py); everything else is copied as uploaded.
  4. insert into photos as `processing`, filed into the photographer's live album (camera roll
     when none) (ON CONFLICT DO NOTHING => duplicates are free)
     and log the upload in import_events (stored / duplicate / rejected): the photographer's import log
  5. delete the claimed file
  6. derive (media/derive.py): metadata, thumbnail, web size, blurhash -> `ready` (or `failed`)
     library/<user_id>/thumbs/<sha[:2]>/<sha>.jpg   800 px
     library/<user_id>/web/<sha[:2]>/<sha>.jpg      1600 px

Each pass also derives photos still `processing` (crash between 4 and 6, or rows that
predate the derive step), and refreshes this worker's row in worker_instances (version,
configuration, last seen) for the admin's system page.

Every step can be replayed after a crash. Invalid files go to quarantine/ (in the ingest area: the library holds
only what the app serves).
"""

import contextlib
import hashlib
import logging
import time
from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from typing import NamedTuple
from zoneinfo import ZoneInfo

import psycopg
from opentelemetry import trace
from psycopg.types.json import Jsonb

from .ingest_area import IngestArea, IngestFile
from .media import metadata
from .media.derive import derive
from .media.formats import MAGIC_LENGTH, extension, family_from_extension, family_from_magic
from .media.jpeg_fit import ImportLimits, fit_jpeg
from .observability import metrics, status
from .observability.telemetry import tracer
from .settings import DEFAULT_CAMERA_TZ, Settings, zone

log = logging.getLogger("erclair_worker")

BACKFILL_BATCH = 20
HEARTBEAT_SECONDS = 15
SETTINGS_TTL_SECONDS = 30  # how long a time zone saved from the admin space may go unnoticed
EXT_FOR_FAMILY = {"jpeg": "jpg"}


class Owner(NamedTuple):
    user_id: str
    limits: ImportLimits
    live_album_id: str | None  # where new photos go; None = camera roll


@contextlib.contextmanager
def optional_db(what: str) -> Generator[None]:
    """Work that must never block ingest: a lost connection propagates (the loop reconnects), any other
    database error is logged (the API may not have migrated yet)."""
    try:
        yield
    except psycopg.OperationalError:
        raise
    except psycopg.Error:
        log.exception("could not %s (is the API migrated?)", what)


def next_pass_in(poll_seconds: float, settles_at: datetime | None, now: datetime, worked: bool) -> float:
    """Seconds to wait before the next pass.

    Right away after a pass that did some work: more files may have arrived meanwhile. Otherwise when the
    youngest upload settles, if that comes before the next poll: a photo shows up as soon as it may be
    taken, not up to a poll interval later.
    """
    if worked:
        return 0.0
    if settles_at is not None:
        return min(poll_seconds, max(0.0, (settles_at - now).total_seconds()))
    return poll_seconds


class Worker:
    def __init__(self, settings: Settings, s3, area: IngestArea, db: psycopg.Connection):
        self.cfg = settings
        self.s3 = s3
        self.area = area
        self.db = db
        self.running = True
        self.started_at = datetime.now(UTC)
        self.reported: list[dict] | None = None  # built on the first heartbeat (runs exiftool once)
        self.beat_at: float | None = None
        self.settles_at: datetime | None = None  # when the first upload left for being too fresh may be taken
        self._saved_tz: tuple[float, ZoneInfo | None] | None = None  # (read at, zone saved by the admin)

    # -- settings --------------------------------------------------------------
    def camera_tz(self) -> ZoneInfo:
        """`WORKER_CAMERA_TIMEZONE`, else the zone saved in the admin space (instance_settings), else Paris.

        The saved zone is read again every `SETTINGS_TTL_SECONDS`, so a change applies without restart.
        """
        if self.cfg.camera_tz is not None:
            return self.cfg.camera_tz
        now = time.monotonic()
        if self._saved_tz is None or now - self._saved_tz[0] >= SETTINGS_TTL_SECONDS:
            saved = None
            with optional_db("read instance_settings"):
                row = self.db.execute(
                    "SELECT value FROM instance_settings WHERE key = 'camera_timezone'", ()
                ).fetchone()
                saved = zone(row[0]) if row else None
            self._saved_tz = (now, saved)
        return self._saved_tz[1] or DEFAULT_CAMERA_TZ

    # -- lookup ----------------------------------------------------------------
    def owner_of(self, ftp_username: str) -> Owner | None:
        row = self.db.execute(
            """
            SELECT id, import_max_px, import_max_bytes, live_album_id
            FROM users WHERE ftp_username = %s
            """,
            (ftp_username,),
        ).fetchone()
        if row is None:
            return None
        return Owner(str(row[0]), ImportLimits(row[1], row[2]), str(row[3]) if row[3] else None)

    # -- one pass --------------------------------------------------------------
    def scan(self) -> int:
        with metrics.SCAN_DURATION.time():
            return self._scan()

    def _scan(self) -> int:
        done = 0
        now = datetime.now(UTC)
        cutoff = now - timedelta(seconds=self.cfg.settle_seconds)
        waiting: list[datetime] = []  # files still in the ingest area after this pass
        self.settles_at = None
        for file in self.area.claimed():  # left by a crash or a failure: listed before any new claim
            if not self.running:
                return done
            done += self.take(file, waiting)
        for file in self.area.uploads():
            if not self.running:
                return done
            if file.uploaded_at > cutoff:
                waiting.append(file.uploaded_at)
                settles = file.uploaded_at + timedelta(seconds=self.cfg.settle_seconds)
                self.settles_at = min(self.settles_at or settles, settles)
                continue
            done += self.take(file, waiting, claim=True)
        # Gauges describe the listing: what is left after this pass, not what it started with.
        metrics.PENDING.set(len(waiting))
        metrics.OLDEST_PENDING.set((now - min(waiting)).total_seconds() if waiting else 0)
        return done

    def take(self, file: IngestFile, waiting: list[datetime], claim: bool = False) -> int:
        """Ingest one file, claiming it first when asked. 1 when done; a failure leaves it for a later pass."""
        self.heartbeat()  # a long burst keeps the worker shown as online
        try:
            if claim:
                claimed = self.area.claim(file)
                if claimed is None:  # being overwritten, or removed: the next listing tells
                    return 0
                file = claimed
            self.consume(file)
        except Exception:
            waiting.append(file.uploaded_at)
            metrics.ERRORS.labels("consume").inc()
            log.exception("failed to consume %s, will retry", file.location)
            return 0
        return 1

    def backfill(self) -> int:
        """Derive photos left `processing` (newest first, so fresh uploads are not starved)."""
        rows = self.db.execute(
            """
            SELECT id, user_id, s3_key, sha256, format, original_name FROM photos
            WHERE status = 'processing' ORDER BY created_at DESC LIMIT %s
            """,
            (BACKFILL_BATCH,),
        ).fetchall()
        for photo_id, user_id, s3_key, sha, family, name in rows:
            if not self.running:
                break
            try:
                data = self.s3.get_object(Bucket=self.cfg.library_bucket, Key=s3_key)["Body"].read()
            except self.s3.exceptions.NoSuchKey:
                log.error("original %s is missing, marking photo %s failed", s3_key, photo_id)
                self.db.execute("UPDATE photos SET status = 'failed' WHERE id = %s", (photo_id,))
                continue
            self.derive_photo(str(photo_id), str(user_id), sha, str(family), data, name)
            metrics.BACKFILL.inc()
        return len(rows)

    def derive_photo(
        self,
        photo_id: str,
        user_id: str,
        sha: str,
        family: str,
        data: bytes,
        name: str,
        uploaded_at: datetime | None = None,
    ) -> None:
        """Build and store derivatives, then record metadata. Replay-safe (deterministic keys).

        `uploaded_at` (fresh uploads only) feeds the camera-to-gallery latency histogram.
        """
        with tracer.start_as_current_span("ingest.derive") as span:
            span.set_attribute("photo.id", photo_id)
            span.set_attribute("photo.format", family)
            result = self._derive_photo(photo_id, user_id, sha, family, data, name)
            span.set_attribute("derive.result", result)
        metrics.DERIVE.labels(family, result).inc()
        if result == "ready" and uploaded_at is not None:
            metrics.UPLOAD_TO_READY.observe(max(0.0, (datetime.now(UTC) - uploaded_at).total_seconds()))

    def _derive_photo(
        self, photo_id: str, user_id: str, sha: str, family: str, data: bytes, name: str
    ) -> str:
        """Returns the derive result: ready, failed or deleted (the photo vanished meanwhile)."""
        try:
            with metrics.DERIVE_DURATION.labels(family).time():
                d = derive(data, family, name, self.camera_tz())
        except Exception:
            log.exception("derive failed for %s", name)
            self.db.execute("UPDATE photos SET status = 'failed' WHERE id = %s", (photo_id,))
            return "failed"
        thumb_key = self.put_derivative(user_id, "thumbs", sha, d.thumb)
        web_key = self.put_derivative(user_id, "web", sha, d.web)
        m = d.meta
        updated = self.db.execute(
            """
            UPDATE photos SET status = %s, thumb_key = %s, web_key = %s, blurhash = %s,
                taken_at = %s, camera_make = %s, camera_model = %s, lens = %s,
                focal_length = %s, aperture = %s, exposure_time = %s, iso = %s, width = %s, height = %s
            WHERE id = %s
            RETURNING id
            """,
            (
                "ready" if d.ok else "failed",
                thumb_key,
                web_key,
                d.blurhash,
                m.taken_at,
                m.make,
                m.model,
                m.lens,
                m.focal_length,
                m.aperture,
                m.exposure_time,
                m.iso,
                d.width,
                d.height,
                photo_id,
            ),
        ).fetchone()
        if updated is None:  # the photographer deleted the photo while it was being derived
            for key in (thumb_key, web_key):
                if key:
                    self.s3.delete_object(Bucket=self.cfg.library_bucket, Key=key)
            log.info("%s was deleted while being derived, dropped its derivatives", name)
            return "deleted"
        log.info(
            "%s %s: %s, %s, %sx%s%s",
            "derived" if d.ok else "no preview for",
            name,
            m.model or "unknown camera",
            m.taken_at.isoformat() if m.taken_at else "no capture time",
            d.width,
            d.height,
            ", web size" if web_key else "",
        )
        return "ready" if d.ok else "failed"

    def put_derivative(self, user_id: str, kind: str, sha: str, body: bytes | None) -> str | None:
        if body is None:
            return None
        key = f"library/{user_id}/{kind}/{sha[:2]}/{sha}.jpg"
        self.s3.put_object(Bucket=self.cfg.library_bucket, Key=key, Body=body, ContentType="image/jpeg")
        return key

    # -- one file --------------------------------------------------------------
    def consume(self, file: IngestFile) -> None:
        started = time.perf_counter()
        outcome = "error"
        with tracer.start_as_current_span("ingest.consume") as span:
            try:
                outcome = self._consume(file)
                span.set_attribute("ingest.outcome", outcome)
            finally:
                metrics.CONSUME_DURATION.labels(outcome).observe(time.perf_counter() - started)

    def _consume(self, up: IngestFile) -> str:
        """Returns the outcome: stored, duplicate, rejected or unknown_user."""
        owner = self.owner_of(up.ftp_username)
        if owner is None:
            log.warning("no app user for ftp account %r, quarantining %s", up.ftp_username, up.location)
            self.area.quarantine(up, "unknown-user")
            metrics.FILES.labels("unknown_user", "").inc()
            return "unknown_user"

        if up.partial:  # abandoned by its transfer: a truncated photo would pass the checks below
            log.warning("%s was never sent in full, quarantining it", up.location)
            self.log_upload(owner.user_id, up.as_named_by_camera(), "rejected", reason="incomplete")
            self.area.quarantine(up, "incomplete")
            metrics.FILES.labels("rejected", "incomplete").inc()
            return "rejected"

        expected = family_from_extension(up.filename)
        if expected is not None and extension(up.filename) not in self.cfg.import_extensions:
            # A format this instance does not import (e.g. RAW of a RAW+JPEG camera): decided on the
            # name alone, so the file is never downloaded; the import log says why it is missing.
            log.info("skipping %s: not in WORKER_IMPORT_EXTENSIONS", up.location)
            self.log_upload(owner.user_id, up, "rejected", reason="excluded")
            self.area.delete(up)
            metrics.FILES.labels("rejected", "excluded").inc()
            return "rejected"

        sha, head, data = self.digest(up)
        family = family_from_magic(head)
        if family is None or family != expected:
            log.warning("rejecting %s: extension=%s content=%s", up.location, expected, family)
            reason = "unsupported" if expected is None else "mismatch"
            self.log_upload(owner.user_id, up, "rejected", reason=reason)
            self.area.quarantine(up, "invalid")
            metrics.FILES.labels("rejected", reason).inc()
            return "rejected"
        return self._store(owner, up, sha, family, data)

    def _store(self, owner: Owner, up: IngestFile, sha: str, family: str, data: bytes) -> str:
        """Store a valid upload as an original, record it, delete it from the ingest area, derive it."""
        ext = EXT_FOR_FAMILY.get(family, up.filename.rsplit(".", 1)[-1].lower())
        dest = f"library/{owner.user_id}/originals/{sha[:2]}/{sha}.{ext}"
        fitted = self.fit(up.location, data, owner.limits) if family == "jpeg" else None
        if family == "jpeg":
            metrics.JPEG_FIT.labels("fitted" if fitted is not None else "unchanged").inc()
        body = data if fitted is None else fitted
        content_type = "image/jpeg" if family == "jpeg" else "application/octet-stream"
        self.s3.put_object(Bucket=self.cfg.library_bucket, Key=dest, Body=body, ContentType=content_type)
        stored = len(body)

        photo_id = self._record(owner, up, dest, family, sha, stored)
        if photo_id and not self._is_stored(dest):
            # The same photo had expired, and the API deleted its objects after ours was written. Unless the
            # photographer just deleted this one: written only while its row is held, so that nothing is left behind.
            with self.db.transaction():
                held = "SELECT 1 FROM photos WHERE id = %s FOR KEY SHARE"
                if self.db.execute(held, (photo_id,)).fetchone():
                    log.warning("original %s was deleted meanwhile, storing it again", dest)
                    self.s3.put_object(
                        Bucket=self.cfg.library_bucket, Key=dest, Body=body, ContentType=content_type
                    )
        self.area.delete(up)
        outcome = "stored" if photo_id else "duplicate"
        metrics.FILES.labels(outcome, "").inc()
        if photo_id:
            metrics.UPLOADED_BYTES.inc(up.size)
            metrics.STORED_BYTES.labels(family).inc(stored)
        log.info(
            "%s %s -> %s (%s, %d bytes%s, %s)",
            outcome,
            up.location,
            dest,
            family,
            stored,
            f", fitted from {up.size}" if fitted is not None else "",
            f"album {owner.live_album_id}" if owner.live_album_id else "camera roll",
        )
        if photo_id:  # a duplicate already has (or will get, via backfill) its derivatives
            trace.get_current_span().set_attribute("photo.id", photo_id)
            self.derive_photo(
                photo_id, owner.user_id, sha, family, fitted or data, up.filename, up.uploaded_at
            )
        return outcome

    def _is_stored(self, key: str) -> bool:
        """False on any doubt (S3 may answer 403 for a missing object): writing it again is harmless."""
        try:
            self.s3.head_object(Bucket=self.cfg.library_bucket, Key=key)
        except self.s3.exceptions.ClientError:
            return False
        return True

    def _record(
        self, owner: Owner, up: IngestFile, dest: str, family: str, sha: str, stored: int
    ) -> str | None:
        """Insert the photo (as `processing`) and its import log line, in one transaction.

        Returns the new photo's id, or None when the library already holds these bytes (a duplicate)."""
        with self.db.transaction():
            row = self.db.execute(
                """
                INSERT INTO photos (user_id, original_name, ftp_path, s3_key, format,
                                    size_bytes, sha256, album_id, received_at, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'processing')
                ON CONFLICT (user_id, sha256) DO NOTHING
                RETURNING id
                """,
                (
                    owner.user_id,
                    up.filename,
                    up.ftp_path,
                    dest,
                    family,
                    stored,
                    sha,
                    owner.live_album_id,
                    up.uploaded_at,
                ),
            ).fetchone()
            if row:
                self.log_upload(owner.user_id, up, "stored", stored=stored, photo_id=str(row[0]))
                return str(row[0])
            # Locked: when the API is deleting this photo, wait to know whether it stays.
            existing = self.db.execute(
                "SELECT id FROM photos WHERE user_id = %s AND sha256 = %s FOR KEY SHARE", (owner.user_id, sha)
            ).fetchone()
            if existing is None:  # not a duplicate any more: the file stays claimed, the next pass stores it
                raise RuntimeError("the photo it duplicates was deleted meanwhile")
            self.log_upload(owner.user_id, up, "duplicate", photo_id=str(existing[0]))
            return None

    def log_upload(
        self,
        user_id: str,
        up: IngestFile,
        outcome: str,
        stored: int | None = None,
        photo_id: str | None = None,
        reason: str | None = None,
    ) -> None:
        """One line of the photographer's import log. Keyed by the upload: a replay logs nothing."""
        self.db.execute(
            """
            INSERT INTO import_events (user_id, received_at, file_name, ftp_path, size_bytes, outcome,
                                       reason, stored_bytes, photo_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (user_id, ftp_path, received_at) DO NOTHING
            """,
            (user_id, up.uploaded_at, up.filename, up.ftp_path, up.size, outcome, reason, stored, photo_id),
        )

    def fit(self, key: str, data: bytes, limits: ImportLimits) -> bytes | None:
        """Apply the import limits; on any decoding error keep the upload as is (never lose a photo)."""
        try:
            return fit_jpeg(data, limits)
        except Exception:
            metrics.JPEG_FIT.labels("error").inc()
            log.exception("could not fit %s to %s, storing it as uploaded", key, limits)
            return None

    def digest(self, up: IngestFile) -> tuple[str, bytes, bytes]:
        """sha256, magic bytes and the whole body (needed by fit and derive), checked against the listed size."""
        h = hashlib.sha256()
        data = bytearray()
        for chunk in self.area.read(up):
            h.update(chunk)
            data += chunk
        if len(data) != up.size:  # the next pass lists the size again
            raise OSError(f"{up.location}: got {len(data)} bytes, {up.size} listed")
        return h.hexdigest(), bytes(data[:MAGIC_LENGTH]), bytes(data)

    # -- system page -----------------------------------------------------------
    def heartbeat(self) -> None:
        """Upsert this worker's row (version, configuration, last seen), at most every 15 s.

        Never blocks ingest: only a lost connection propagates (the loop reconnects).
        """
        now = time.monotonic()
        if self.beat_at is not None and now - self.beat_at < HEARTBEAT_SECONDS:
            return
        self.beat_at = now
        if self.reported is None:
            self.reported = self.cfg.reported()
        zone_in_use = self.camera_tz().key  # the zone may have been changed in the admin space since
        config = [
            {**e, "value": zone_in_use} if e["name"] == "WORKER_CAMERA_TIMEZONE" else e for e in self.reported
        ]
        with optional_db("report to worker_instances"):
            self.db.execute(
                """
            INSERT INTO worker_instances (id, version, config, started_at, last_seen_at)
            VALUES (%s, %s, %s, %s, now())
            ON CONFLICT (id) DO UPDATE SET version = EXCLUDED.version, config = EXCLUDED.config,
                started_at = EXCLUDED.started_at, last_seen_at = now()
            """,
                (self.cfg.instance_id, status.app_version(), Jsonb(config), self.started_at),
            )

    def forget_stale_instances(self) -> None:
        """Rows of workers that crashed or were scaled away without a clean shutdown."""
        self.db.execute(
            "DELETE FROM worker_instances WHERE last_seen_at < now() - interval '1 day' AND id <> %s",
            (self.cfg.instance_id,),
        )

    def unregister(self) -> None:
        with contextlib.suppress(Exception):
            self.db.execute("DELETE FROM worker_instances WHERE id = %s", (self.cfg.instance_id,))

    def reconnect(self) -> None:
        metrics.DB_RECONNECTS.inc()
        with contextlib.suppress(Exception):
            self.db.close()
        try:
            self.db = psycopg.connect(self.cfg.database_url, autocommit=True)
        except psycopg.OperationalError:
            log.warning("database still unreachable, retrying next pass")

    def run(self) -> None:
        log.info("watching the ingest area of %s every %ss", self.cfg.sftpgo_url, self.cfg.poll_seconds)
        if not metadata.available():
            log.error(
                "exiftool not found: no camera metadata and no RAW previews (JPEG thumbnails still work)"
            )
        try:
            self.forget_stale_instances()
        except psycopg.Error:
            log.exception("could not clean up worker_instances")
        while self.running:
            worked = False
            try:
                self.heartbeat()
                worked = self.scan() > 0
                worked = self.backfill() > 0 or worked
                metrics.pass_done()
            except psycopg.OperationalError:
                metrics.ERRORS.labels("database").inc()
                log.exception("database connection lost, reconnecting")
                self.reconnect()
            except Exception:
                metrics.ERRORS.labels("loop").inc()
                log.exception("scan failed")
            time.sleep(next_pass_in(self.cfg.poll_seconds, self.settles_at, datetime.now(UTC), worked))
