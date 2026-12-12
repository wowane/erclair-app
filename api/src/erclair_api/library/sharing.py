"""Album sharing: a public link `/a/<slug>` (and its QR code), optionally behind a password.

- The slug is derived from the album name ("Mariage Claire & Tom" -> `mariage-claire-tom`),
  numbered when taken, editable by the photographer, and unique across the instance. Guests
  may type it in any case: it is matched in lowercase.
- With a password, a guest unlocks the album once; the browser then keeps an HttpOnly cookie
  holding an HMAC of (album id, password hash). Changing or removing the password changes
  the hash, so every cookie handed out before stops working.
- Guests get what the photographer shared: derivatives for browsing, the original JPEG to download
  or save, and the shot details (camera, lens, exposure, size, format). Never a RAW: for those they
  only get the web size.
  Never the FTP path, the album or reception data. Photos without a thumbnail yet are not listed.
"""

import hashlib
import hmac
import re
import unicodedata
import uuid

from flask import current_app, request
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ..accounts import contact
from ..db import pagination, session_scope
from ..db.models import Album, Photo, User
from ..errors import ApiError
from ..observability import metrics
from ..security.passwords import DUMMY_HASH, hash_password, verify_password
from ..serializers import camera_label
from ..services import storage
from . import archives
from .albums import PAGE_MAX, album_or_404, photo_page, share_view

SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,58}[a-z0-9])$")
SLUG_BASE_MAX_LEN = 50  # leaves room for a "-<n>" suffix
SLUG_CLAIM_ATTEMPTS = 5
PASSWORD_MIN_LEN = 4
ACCESS_COOKIE_PREFIX = "erclair_album_"
ACCESS_DAYS = 30


def slugify(name: str) -> str:
    """ "Mariage Claire & Tom" -> "mariage-claire-tom": lowercase ASCII words joined by hyphens."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    slug = "-".join(re.findall(r"[a-z0-9]+", ascii_name))[:SLUG_BASE_MAX_LEN].strip("-")
    return slug if len(slug) >= 3 else f"album-{slug}".strip("-")


def normalize_slug(slug: str) -> str:
    slug = slug.strip().lower()
    if not SLUG_RE.fullmatch(slug) or "--" in slug:
        raise ApiError(
            400,
            "invalid_share_slug",
            "3 to 60 characters: lowercase letters, digits and single hyphens.",
            field="slug",
        )
    return slug


def _free_slug(db, base: str) -> str:
    taken = set(db.scalars(select(Album.share_slug).where(Album.share_slug.like(f"{base}%"))))
    n, slug = 1, base
    while slug in taken:
        n += 1
        slug = f"{base}-{n}"
    return slug


def _claim_derived_slug(db, album: Album) -> None:
    """Give `album` the first free address derived from its name. Nobody chose it: when another album
    claims it first, look again instead of reporting it taken."""
    base = slugify(album.name)
    for _ in range(SLUG_CLAIM_ATTEMPTS):
        try:
            with db.begin_nested():  # a savepoint: a collision does not abort the whole transaction
                album.share_slug = _free_slug(db, base)
            return
        except IntegrityError:
            continue
    raise _slug_taken()


def _slug_taken() -> ApiError:
    return ApiError(409, "share_slug_taken", "This address is already used.", field="slug")


def update_share(user: User, album_id: uuid.UUID, fields: dict) -> dict:
    """Share the album (if needed) and apply `fields`.

    `slug`: absent keeps it (or derives one from the name); a string sets it.
    `password`: absent keeps it; null removes it; a string sets it.
    """
    with session_scope() as db:
        album = album_or_404(db, user, album_id)
        if fields.get("slug") is not None:
            slug = normalize_slug(fields["slug"])
            other = db.scalar(select(Album.id).where(Album.share_slug == slug, Album.id != album.id))
            if other is not None:
                raise _slug_taken()
            album.share_slug = slug
        elif album.share_slug is None:
            _claim_derived_slug(db, album)
        if "password" in fields:
            password = fields["password"]
            if password is not None and len(password) < PASSWORD_MIN_LEN:
                raise ApiError(400, "share_password_too_short", "At least 4 characters.", field="password")
            album.share_password_hash = hash_password(password) if password else None
        try:
            db.flush()
        except IntegrityError:  # two albums claimed the same slug at once
            raise _slug_taken() from None
        view = share_view(album)
        assert view is not None  # the album was shared above
        return view


def stop_share(user: User, album_id: uuid.UUID) -> None:
    """Unshare: the link 404s and the password (hence every guest cookie) is forgotten."""
    with session_scope() as db:
        album = album_or_404(db, user, album_id)
        album.share_slug = None
        album.share_password_hash = None


# -- guests --------------------------------------------------------------------------


def access_cookie_name(album: Album) -> str:
    return f"{ACCESS_COOKIE_PREFIX}{album.id.hex}"


def access_token(album: Album) -> str:
    key = current_app.config["CFG"].secret_key.encode()
    message = f"{album.id}:{album.share_password_hash}".encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def _can_view(album: Album) -> bool:
    if album.share_password_hash is None:
        return True
    cookie = request.cookies.get(access_cookie_name(album), "")
    return hmac.compare_digest(cookie, access_token(album))


def _find_shared(db, slug: str) -> tuple[Album, User] | None:
    """The shared album behind `slug` and its owner; none when unknown or the photographer is suspended
    (a suspended photographer's links stop working too)."""
    album = db.scalar(select(Album).where(Album.share_slug == slug.strip().lower()))
    if album is None:
        return None
    owner = db.get_one(User, album.user_id)
    return None if owner.disabled else (album, owner)


def _shared_album(db, slug: str) -> tuple[Album, User]:
    found = _find_shared(db, slug)
    if found is None:
        raise ApiError(404, "not_found", "Album not found.")
    return found


def _viewable(album: Album):
    """Photos a guest may see: in the album, with a thumbnail built."""
    return (Photo.user_id == album.user_id, Photo.album_id == album.id, Photo.thumb_key.is_not(None))


def serialize_public_photo(p: Photo) -> dict:
    return {
        "id": str(p.id),
        "name": p.original_name,
        "format": p.format.value,
        "size_bytes": p.size_bytes,
        "has_thumb": True,
        "has_web": p.web_key is not None,
        "blurhash": p.blurhash,
        "width": p.width,
        "height": p.height,
        "taken_at": p.taken_at.isoformat() if p.taken_at else None,
        "camera": camera_label(p.camera_make, p.camera_model),
        "lens": p.lens,
        "focal_length": p.focal_length,
        "aperture": p.aperture,
        "exposure_time": p.exposure_time,
        "iso": p.iso,
        "sort_at": p.sort_at.isoformat(),
    }


def public_album(slug: str) -> dict:
    """What the guest page shows before (and around) the photos. Never the photos when locked."""
    with session_scope() as db:
        album, owner = _shared_album(db, slug)
        unlocked = _can_view(album)
        body = {
            "slug": album.share_slug,
            "name": album.name,
            "photographer": owner.name,
            "protected": album.share_password_hash is not None,
            "unlocked": unlocked,
        }
        if not unlocked:
            return body
        count, first, last = db.execute(
            select(func.count(Photo.id), func.min(Photo.sort_at), func.max(Photo.sort_at)).where(
                *_viewable(album)
            )
        ).one()
        cover = db.scalar(select(Photo).where(*_viewable(album)).order_by(Photo.sort_at.desc()).limit(1))
        avatar_url = (
            storage().signed_url(owner.avatar_key, "avatar.jpg", inline=True) if owner.avatar_key else None
        )
        return {
            **body,
            "profile": contact.public_profile(owner, avatar_url),
            "live": owner.live_album_id == album.id,
            "count": count,
            "first_at": first.isoformat() if first else None,
            "last_at": last.isoformat() if last else None,
            "cover": serialize_public_photo(cover) if cover else None,
        }


def _unlocked_album(db, slug: str) -> Album:
    album, _ = _shared_album(db, slug)
    if not _can_view(album):
        raise ApiError(401, "album_locked", "This album is protected by a password.")
    return album


def public_page(slug: str, limit: int, cursor: str | None = None) -> dict:
    """One page of a shared album, newest capture first (same cursor as the private gallery)."""
    limit = pagination.page_limit(limit, PAGE_MAX)
    with session_scope() as db:
        album = _unlocked_album(db, slug)
        photos, next_cursor = photo_page(db, _viewable(album), limit, cursor)
        return {"photos": [serialize_public_photo(p) for p in photos], "next_cursor": next_cursor}


def unlock(slug: str, password: str) -> tuple[str, str]:
    """Check the album password; returns (cookie name, cookie value)."""
    with session_scope() as db:
        found = _find_shared(db, slug)
        album = found[0] if found else None
        stored = album.share_password_hash if album else None
        ok = verify_password(stored or DUMMY_HASH, password)
        if album is None:
            metrics.GUEST_UNLOCKS.labels("not_found").inc()
            raise ApiError(404, "not_found", "Album not found.")
        if stored is not None and not ok:
            metrics.GUEST_UNLOCKS.labels("wrong_password").inc()
            raise ApiError(401, "wrong_share_password", "Incorrect password.", field="password")
        metrics.GUEST_UNLOCKS.labels("success").inc()
        return access_cookie_name(album), access_token(album)


def public_photo(slug: str, photo_id: uuid.UUID) -> Photo:
    with session_scope() as db:
        album = _unlocked_album(db, slug)
        photo = db.scalar(select(Photo).where(Photo.id == photo_id, *_viewable(album)))
    if photo is None:
        raise ApiError(404, "not_found", "Photo not found.")
    return photo


# -- the guests' archive (see archives.py): only once the album is unlocked --------------


def public_archive(slug: str) -> dict:
    with session_scope() as db:
        return {"archive": archives.guest_archive(db, _unlocked_album(db, slug))}


def request_public_archive(slug: str) -> dict:
    """Ask for the guests' archive: does nothing while it is up to date or on its way. Not while the album is live
    (every new photo would make it stale): it is prepared when the live stops."""
    with session_scope() as db:
        album = _unlocked_album(db, slug)
        if db.get_one(User, album.user_id).live_album_id == album.id:
            raise ApiError(
                409, "album_live", "This album is live: its archive is prepared when the event ends."
            )
        return {"archive": archives.request_guest_archive(db, album)}


def public_archive_download(slug: str) -> tuple[str, str]:
    with session_scope() as db:
        return archives.guest_download(db, _unlocked_album(db, slug))
