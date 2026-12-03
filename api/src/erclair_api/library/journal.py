"""The photographer's import log: every file received over FTP, grouped into imports.

The worker writes one `import_events` row per upload (stored, duplicate or rejected). An
*import* is a run of uploads with no pause longer than `IMPORT_GAP`: the time the camera was
shooting and sending. Imports are computed on read (window functions), so the grouping can
change without a migration. An import is `live` while its last file is more recent than the gap.

Imports are identified by their first event id; their files are paged newest first.
"""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text

from ..db import pagination, session_scope
from ..db.models import Album, ImportEvent, ImportOutcome, Photo, User
from ..errors import ApiError
from ..serializers import camera_label, serialize_photo

IMPORT_GAP = timedelta(minutes=15)
PREVIEWS = 5
SESSIONS_MAX = 50
FILES_MAX = 200
FILTERS = ("all", *(o.value for o in ImportOutcome))

# One row per import of the user, newest first. `starts` marks an event more than the gap after
# the previous one; the running sum of it numbers the imports.
_SESSIONS = text(
    """
    WITH marked AS (
        SELECT e.*,
               CASE WHEN lag(e.received_at) OVER w IS NULL
                      OR e.received_at - lag(e.received_at) OVER w > :gap THEN 1 ELSE 0 END AS starts
        FROM import_events e
        WHERE e.user_id = :user_id
        WINDOW w AS (ORDER BY e.received_at, e.id)
    ), numbered AS (
        SELECT m.*, sum(m.starts) OVER (ORDER BY m.received_at, m.id) AS n FROM marked m
    )
    SELECT (array_agg(s.id ORDER BY s.received_at, s.id))[1] AS id,
           min(s.received_at) AS started_at,
           max(s.received_at) AS ended_at,
           count(*) AS total,
           count(*) FILTER (WHERE s.outcome = 'stored') AS stored,
           count(*) FILTER (WHERE s.outcome = 'duplicate') AS duplicate,
           count(*) FILTER (WHERE s.outcome = 'rejected') AS rejected,
           count(*) FILTER (WHERE s.outcome = 'stored' AND s.stored_bytes < s.size_bytes) AS fitted,
           count(*) FILTER (WHERE s.outcome = 'stored' AND s.photo_id IS NULL) AS deleted,
           count(p.id) FILTER (WHERE p.status = 'processing') AS processing,
           count(p.id) FILTER (WHERE p.status = 'failed') AS failed,
           coalesce(sum(s.size_bytes), 0) AS received_bytes,
           coalesce(sum(s.stored_bytes) FILTER (WHERE s.outcome = 'stored'), 0) AS stored_bytes,
           array_remove(array_agg(DISTINCT CASE WHEN coalesce(p.camera_make, p.camera_model) IS NOT NULL
               THEN coalesce(p.camera_make, '') || chr(31) || coalesce(p.camera_model, '') END), NULL)
               AS cameras,
           array_remove(array_agg(DISTINCT p.album_id), NULL) AS albums,
           bool_or(p.id IS NOT NULL AND p.album_id IS NULL) AS in_roll,
           (array_agg(p.id ORDER BY s.received_at DESC, s.id DESC) FILTER (WHERE p.id IS NOT NULL))[1:5]
               AS previews
    FROM numbered s
    LEFT JOIN photos p ON p.id = s.photo_id AND s.outcome = 'stored'
    GROUP BY s.n
    HAVING min(s.received_at) < :before
    ORDER BY started_at DESC
    LIMIT :limit
    """
)

# Where the import starting at :start ends: the first event followed by a pause longer than the gap.
_SESSION_END = text(
    """
    SELECT received_at FROM (
        SELECT received_at, id, lead(received_at) OVER (ORDER BY received_at, id) AS next
        FROM import_events WHERE user_id = :user_id AND received_at >= :start
    ) e
    WHERE next IS NULL OR next - received_at > :gap
    ORDER BY received_at, id
    LIMIT 1
    """
)


def _album_names(db, user: User, ids) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    rows = db.execute(select(Album.id, Album.name).where(Album.user_id == user.id, Album.id.in_(set(ids))))
    return dict(rows.all())


def _cameras(pairs: list[str]) -> list[str]:
    labels = {camera_label(*(part or None for part in pair.split("\x1f"))) for pair in pairs}
    return sorted(label for label in labels if label)


def list_imports(user: User, limit: int = 20, before: str | None = None) -> dict:
    """The user's imports, newest first; `next_before` fetches older ones."""
    limit = pagination.page_limit(limit, SESSIONS_MAX)
    now = datetime.now(UTC)
    bound = pagination.decode_cursor(before, int)[0] if before else now + timedelta(days=1)
    with session_scope() as db:
        rows = db.execute(
            _SESSIONS, {"user_id": user.id, "gap": IMPORT_GAP, "before": bound, "limit": limit + 1}
        ).all()
        rows, more = pagination.split_page(rows, limit)
        names = _album_names(db, user, [a for r in rows for a in r.albums])
        preview_ids = [p for r in rows for p in (r.previews or [])]
        photos = (
            {p.id: p for p in db.scalars(select(Photo).where(Photo.id.in_(preview_ids)))}
            if preview_ids
            else {}
        )
        sessions = [
            {
                "id": str(r.id),
                "started_at": r.started_at.isoformat(),
                "ended_at": r.ended_at.isoformat(),
                "live": now - r.ended_at <= IMPORT_GAP,
                "counts": {
                    "total": r.total,
                    "stored": r.stored,
                    "duplicate": r.duplicate,
                    "rejected": r.rejected,
                    "fitted": r.fitted,
                    "deleted": r.deleted,
                    "processing": r.processing,
                    "failed": r.failed,
                },
                "received_bytes": int(r.received_bytes),
                "stored_bytes": int(r.stored_bytes),
                "cameras": _cameras(r.cameras),
                "albums": [{"id": str(a), "name": names[a]} for a in r.albums if a in names],
                "in_roll": bool(r.in_roll),
                "previews": [serialize_photo(photos[p]) for p in (r.previews or []) if p in photos],
            }
            for r in rows
        ]
    return {
        "gap_minutes": int(IMPORT_GAP.total_seconds() // 60),
        "imports": sessions,
        "next_before": pagination.encode_cursor(rows[-1].started_at, rows[-1].id) if more else None,
    }


def _serialize_event(e: ImportEvent, photo: Photo | None, album: str | None) -> dict:
    return {
        "id": str(e.id),
        "received_at": e.received_at.isoformat(),
        "name": e.file_name,
        "ftp_path": e.ftp_path,
        "size_bytes": e.size_bytes,
        "stored_bytes": e.stored_bytes,
        "outcome": e.outcome.value,
        "reason": e.reason,
        "album": album,
        "photo": serialize_photo(photo) if photo else None,
    }


def import_files(
    user: User, import_id: int, outcome: str = "all", limit: int = 100, cursor: str | None = None
) -> dict:
    """Files of one import, newest first, optionally one outcome only. The photo is where it is now."""
    if outcome not in FILTERS:
        raise ApiError(400, "invalid_input", "Unknown outcome filter.", field="outcome")
    limit = pagination.page_limit(limit, FILES_MAX)
    with session_scope() as db:
        first = db.get(ImportEvent, import_id)
        if first is None or first.user_id != user.id:
            raise ApiError(404, "not_found", "Import not found.")
        end = db.scalar(_SESSION_END, {"user_id": user.id, "start": first.received_at, "gap": IMPORT_GAP})
        query = (
            select(ImportEvent, Photo, Album.name)
            .outerjoin(Photo, Photo.id == ImportEvent.photo_id)
            .outerjoin(Album, Album.id == Photo.album_id)
            .where(
                ImportEvent.user_id == user.id,
                ImportEvent.received_at >= first.received_at,
                ImportEvent.received_at <= end,
            )
        )
        if outcome != "all":
            query = query.where(ImportEvent.outcome == ImportOutcome(outcome))
        if cursor:
            at, event_id = pagination.decode_cursor(cursor, int)
            query = query.where(pagination.older_than(ImportEvent.received_at, ImportEvent.id, at, event_id))
        fetched = db.execute(
            query.order_by(ImportEvent.received_at.desc(), ImportEvent.id.desc()).limit(limit + 1)
        ).all()
        rows, more = pagination.split_page(fetched, limit)
        last = rows[-1][0] if rows else None
        return {
            "files": [_serialize_event(e, photo, album) for e, photo, album in rows],
            "next_cursor": pagination.encode_cursor(last.received_at, last.id) if more and last else None,
        }


def recent_files(user: User, limit: int) -> list[dict]:
    """The latest files received, whatever their import: the space page's feed."""
    with session_scope() as db:
        rows = db.execute(
            select(ImportEvent, Photo, Album.name)
            .outerjoin(Photo, Photo.id == ImportEvent.photo_id)
            .outerjoin(Album, Album.id == Photo.album_id)
            .where(ImportEvent.user_id == user.id)
            .order_by(ImportEvent.received_at.desc(), ImportEvent.id.desc())
            .limit(limit)
        ).all()
        return [_serialize_event(e, photo, album) for e, photo, album in rows]
