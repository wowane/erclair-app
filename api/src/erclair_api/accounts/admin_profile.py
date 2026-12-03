"""The admin's view of a photographer: who they are and how they use the service, without their photos.

Counts and dates only. Album names are shown for shared albums (their link is public anyway), never
for private ones; no photo, thumbnail or file name. The photographer's space stays one explicit
step further (`/admin/users/<id>/space`).
"""

from sqlalchemy import func, select

from ..db import session_scope
from ..db.models import Album, Photo, User
from ..library.journal import list_imports
from ..library.space import NO_PHOTOS, photo_stats
from ..serializers import ftp_status, serialize_user
from ..services import sftpgo

PROFILE_IMPORTS = 5


def _albums(db, user: User) -> dict:
    counts = dict(
        db.execute(
            select(Photo.album_id, func.count(Photo.id))
            .where(Photo.user_id == user.id)
            .group_by(Photo.album_id)
        ).all()
    )
    albums = db.scalars(select(Album).where(Album.user_id == user.id).order_by(Album.created_at.desc())).all()
    shared = [a for a in albums if a.share_slug is not None]
    return {
        "count": len(albums),
        "live": user.live_album_id is not None,
        "roll_count": counts.get(None, 0),
        "shared": [
            {
                "id": str(a.id),
                "name": a.name,
                "slug": a.share_slug,
                "protected": a.share_password_hash is not None,
                "count": counts.get(a.id, 0),
            }
            for a in shared
        ],
    }


def _import_row(i: dict) -> dict:
    """An import without its previews, album names or file names."""
    return {
        "id": i["id"],
        "started_at": i["started_at"],
        "ended_at": i["ended_at"],
        "live": i["live"],
        "counts": i["counts"],
        "received_bytes": i["received_bytes"],
        "cameras": i["cameras"],
    }


def admin_profile(user: User) -> dict:
    sftp_user = sftpgo().get_user(user.ftp_username) if user.ftp_username else None
    with session_scope() as db:
        stats = photo_stats(db, [user.id]).get(user.id, NO_PHOTOS)
        albums = _albums(db, user)
    return {
        "user": serialize_user(user),
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
        "ftp": ftp_status(sftp_user) if user.ftp_username else None,
        "photos": stats,
        "albums": albums,
        "imports": [_import_row(i) for i in list_imports(user, limit=PROFILE_IMPORTS)["imports"]],
    }
