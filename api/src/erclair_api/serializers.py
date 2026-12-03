"""JSON shapes of users and photos, as the web app reads them."""

from datetime import UTC, datetime

from .db.models import Photo, User
from .services import storage


def _ms_to_iso(ms: int | None) -> str | None:
    if not ms:
        return None
    return datetime.fromtimestamp(ms / 1000, tz=UTC).isoformat()


def ftp_status(sftp_user: dict | None) -> dict:
    if sftp_user is None:
        return {"exists": False}
    return {
        "exists": True,
        "enabled": sftp_user.get("status") == 1,
        "last_login": _ms_to_iso(sftp_user.get("last_login")),
        "used_bytes": sftp_user.get("used_quota_size", 0),
        "used_files": sftp_user.get("used_quota_files", 0),
    }


def camera_label(make: str | None, model: str | None) -> str | None:
    """ "Sony ILCE-7M4", "Canon EOS R5" (not "Canon Canon EOS R5"), "Nikon Z 6_2"."""
    if not model:
        return make
    brand = make.split()[0] if make and make.strip() else ""
    if brand.isupper() and len(brand) > 3:  # SONY, NIKON, FUJIFILM; keep short ones like OM
        brand = brand.capitalize()
    if not brand or model.lower().startswith(brand.lower()):
        # Nikon writes "NIKON Z 6_2": keep the model, fix the shouting brand.
        return brand + model[len(brand) :] if brand else model
    return f"{brand} {model}"


def serialize_user(user: User) -> dict:
    return {
        "id": str(user.id),
        "login": user.login,
        "email": user.email,
        "name": user.name,
        "role": user.role.value,
        "ftp_username": user.ftp_username,
        "disabled": user.disabled,
        "avatar_url": storage().signed_url(user.avatar_key, "avatar.jpg", inline=True)
        if user.avatar_key
        else None,
        "bio": user.bio,
        "links": user.links or [],
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


def serialize_photo(p: Photo) -> dict:
    return {
        "id": str(p.id),
        "name": p.original_name,
        "ftp_path": p.ftp_path,
        "format": p.format.value,
        "size_bytes": p.size_bytes,
        "status": p.status.value,
        "has_thumb": p.thumb_key is not None,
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
        "album_id": str(p.album_id) if p.album_id else None,
        "received_at": p.received_at.isoformat(),
        "sort_at": p.sort_at.isoformat(),
        "created_at": p.created_at.isoformat(),
    }
