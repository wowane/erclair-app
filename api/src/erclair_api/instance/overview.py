"""The admin's list of accounts: who they are, their FTP account and how much they store."""

from sqlalchemy import select

from ..db import session_scope
from ..db.models import Role, User
from ..library.space import NO_PHOTOS, photo_stats
from ..serializers import ftp_status, serialize_user
from ..services import sftpgo


def admin_overview() -> dict:
    sftp_users = sftpgo().list_users()
    with session_scope() as db:
        users = db.scalars(select(User).order_by(User.created_at.desc())).all()
        stats = photo_stats(db, [u.id for u in users])
    counts = [stats.get(u.id, NO_PHOTOS) for u in users]
    photographers = [u for u in users if u.role == Role.photographer]
    return {
        "users": [
            {
                **serialize_user(u),
                "ftp": ftp_status(sftp_users.get(u.ftp_username)) if u.ftp_username else None,
                "photos": photos,
            }
            for u, photos in zip(users, counts, strict=True)
        ],
        "totals": {
            "photographers": len(photographers),
            "active": sum(1 for u in photographers if not u.disabled),
            "photos": sum(c["count"] for c in counts),
            "bytes": sum(c["bytes"] for c in counts),
        },
    }
