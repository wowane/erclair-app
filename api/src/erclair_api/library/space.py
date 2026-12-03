"""A photographer's space: the screen made of their live album, latest photos, imports and FTP account."""

from flask import current_app
from sqlalchemy import func, select

from ..db import session_scope
from ..db.models import Photo, User
from ..serializers import ftp_status, serialize_photo, serialize_user
from ..services import ingest_area, sftpgo
from .albums import live_album
from .import_presets import import_view
from .journal import list_imports, recent_files

# The "Latest photos" card only shows the newest uploads; the full gallery comes with albums.
SPACE_FILES = 8  # latest received files on the space page, under their import
SPACE_IMPORTS = SPACE_FILES  # enough for every file shown to have its import
RECENT_PHOTOS_LIMIT = 11  # the space's live wall (web/src/lib/wall.ts: WALL_SIZE) and phone hero

NO_PHOTOS = {"count": 0, "bytes": 0, "last_at": None}


def photo_stats(db, user_ids) -> dict:
    rows = db.execute(
        select(
            Photo.user_id,
            func.count(Photo.id),
            func.coalesce(func.sum(Photo.size_bytes), 0),
            func.max(Photo.created_at),
        )
        .where(Photo.user_id.in_(user_ids))
        .group_by(Photo.user_id)
    ).all()
    return {
        uid: {"count": c, "bytes": int(b), "last_at": last.isoformat() if last else None}
        for uid, c, b, last in rows
    }


def space_view(user: User) -> dict:
    """Everything the 'My space' screen needs for one photographer."""
    cfg = current_app.config["CFG"]
    ftp_server = sftpgo()
    sftp_user = ftp_server.get_user(user.ftp_username) if user.ftp_username else None
    with session_scope() as db:
        stats = photo_stats(db, [user.id]).get(user.id, NO_PHOTOS)
        recent = db.scalars(
            select(Photo)
            .where(Photo.user_id == user.id)
            .order_by(Photo.created_at.desc())
            .limit(RECENT_PHOTOS_LIMIT)
        ).all()
    return {
        "user": serialize_user(user),
        "ftp": {
            "host": cfg.ftp_public_host,
            "port": cfg.ftp_public_port,
            "username": user.ftp_username,
            "directory": "/",
            "mode": "passive",
            "protocol": ftp_server.ftp_protocol(),
            "allowed_formats": ["JPEG", "RAW"],
            **ftp_status(sftp_user),
        },
        "pending": ingest_area().pending(user.ftp_username) if user.ftp_username else [],
        "photos": {**stats, "recent": [serialize_photo(p) for p in recent]},
        "import": import_view(user),
        "live_album": live_album(user),
        "imports": list_imports(user, limit=SPACE_IMPORTS)["imports"],
        "recent_files": recent_files(user, SPACE_FILES),
    }
