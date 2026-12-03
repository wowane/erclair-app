"""The picture at the top of the invitation and reset e-mails: a default per language, or one the admin uploaded.

The defaults are static files of the web app (`web/public/mail-banner-<locale>.png`). They show erclair's identity,
so an instance with its own gets none until the admin uploads one (its name and logo head the message instead,
see `mail/layout.py`). An uploaded picture is served to anyone at `/api/public/mail/banner` (an e-mail cannot carry
a login). It holds nothing private: the admin chooses it.
"""

from ..errors import ApiError
from ..instance import branding, images, settings

KEY = "mail_banner"
MAX_BYTES = 300 * 1024
MAX_PX = 2400
PATH = "/api/public/mail/banner"


def current() -> tuple[bytes, str] | None:
    """(bytes, content type) of the admin's picture, None when none was uploaded."""
    return images.load(KEY)


def path() -> str | None:
    """Where the banner is served from, relative to the web app's address; None: no banner. The address changes
    with the picture (`v`), so mail clients and caches fetch the new one."""
    custom = current()
    if custom is not None:
        return f"{PATH}?v={images.version(custom[0])}"
    if branding.current().own:
        return None
    return f"/mail-banner-{settings.get('locale')}.png"


def url(public_url: str) -> str:
    found = path()
    return public_url.rstrip("/") + found if found else ""


def state() -> dict:
    return {"custom": current() is not None, "path": path()}


def _invalid(message: str) -> ApiError:
    return ApiError(400, "invalid_banner", message, field="image")


def set_custom(encoded: str) -> dict:
    data = images.decode(
        encoded,
        invalid=_invalid,
        types=("image/png", "image/jpeg"),
        max_bytes=MAX_BYTES,
        max_px=(MAX_PX, MAX_PX),
    )
    images.save(KEY, data)
    return state()


def reset() -> dict:
    images.delete(KEY)
    return state()
