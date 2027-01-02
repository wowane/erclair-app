"""The photographer's photo library: permanent deletion.

A photo owns every object stored for it: the original and its derivatives, all keyed by the
file's sha256 under `library/<user_id>/` (unique per user, so no other row shares them). The row
goes first, so the gallery never shows a photo whose files are gone; the objects follow. A failed
S3 call leaves orphan objects (logged), never a broken photo.
"""

import logging
import uuid

from sqlalchemy import delete

from ..db import session_scope
from ..db.models import Photo, User
from ..services import storage

log = logging.getLogger(__name__)

DELETE_MAX = 500


def derivative_keys(user_id: uuid.UUID, sha: str) -> list[str]:
    """Where the worker writes derivatives (worker `put_derivative`): deleted even when the row
    does not reference them yet, in case the worker is deriving the photo right now."""
    return [f"library/{user_id}/{kind}/{sha[:2]}/{sha}.jpg" for kind in ("thumbs", "web")]


def object_keys(
    user_id: uuid.UUID, s3_key: str, thumb_key: str | None, web_key: str | None, sha: str
) -> set[str]:
    """Every object a photo owns."""
    return {k for k in (s3_key, thumb_key, web_key) if k} | set(derivative_keys(user_id, sha))


def delete_photos(user: User, ids: list[uuid.UUID]) -> int:
    """Permanently delete the user's photos among `ids`; others' and unknown ids are ignored.

    Returns how many photos were deleted.
    """
    with session_scope() as db:
        rows = db.execute(
            delete(Photo)
            .where(Photo.user_id == user.id, Photo.id.in_(set(ids)))
            .returning(Photo.s3_key, Photo.thumb_key, Photo.web_key, Photo.sha256)
        ).all()
    keys: set[str] = set()
    for s3_key, thumb_key, web_key, sha in rows:
        keys |= object_keys(user.id, s3_key, thumb_key, web_key, sha)
    if keys:
        try:
            storage().delete_keys(sorted(keys))
        except Exception:
            log.exception("photos of %s deleted, but %d objects could not be removed", user.id, len(keys))
    return len(rows)
