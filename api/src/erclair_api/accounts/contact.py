"""A photographer's public profile: what guests of a shared album see and can use to get in touch.

Everything here is optional and chosen by the photographer: a bio and a short list of links, each one
typed by the photographer (phone, e-mail, website, Instagram, WhatsApp…), the type picking its logo and
its action. Values are normalised on the way in (a website gets `https://`, an Instagram URL becomes
its handle), so the web app can build links from them without trusting free text: only `http(s)`,
`tel:`, `mailto:` and wa.me links are ever produced.
"""

import re
from urllib.parse import urlsplit

from ..db import session_scope
from ..db.models import Role, User
from ..errors import ApiError
from ..serializers import serialize_user
from ..validation import is_email

BIO_MAX = 300
PHONE_RE = re.compile(r"^\+?[0-9 ().\-]{6,28}$")
HANDLE_RE = re.compile(r"^[a-z0-9._]{1,30}$")
LINKS_MAX = 8
INSTAGRAM_HOSTS = {"instagram.com", "www.instagram.com", "instagr.am"}
X_HOSTS = {"x.com", "www.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com"}
TIKTOK_HOSTS = {"tiktok.com", "www.tiktok.com"}


def clean_bio(value: str | None) -> str | None:
    value = (value or "").replace("\r\n", "\n").strip()
    if not value:
        return None
    if len(value) > BIO_MAX:
        raise ValueError(f"At most {BIO_MAX} characters.")
    if any(ord(c) < 32 and c != "\n" for c in value):
        raise ValueError("Invalid characters.")
    return value


def clean_phone(value: str | None) -> str | None:
    value = " ".join((value or "").split())
    if not value:
        return None
    digits = sum(c.isdigit() for c in value)
    if not PHONE_RE.match(value) or not 6 <= digits <= 15:
        raise ValueError("Enter a phone number such as +33 6 12 34 56 78.")
    return value


def clean_website(value: str | None) -> str | None:
    value = (value or "").strip()
    if not value:
        return None
    if "://" not in value:
        value = f"https://{value}"
    try:
        parts = urlsplit(value)
        host = parts.hostname
    except ValueError:
        parts, host = None, None
    if (
        parts is None
        or parts.scheme not in {"http", "https"}
        or not host
        or "." not in host
        or any(c.isspace() for c in value)
        or len(value) > 200
    ):
        raise ValueError("Use an address such as https://www.example.com.")
    return value.rstrip("/") if not parts.path.strip("/") and not parts.query else value


def clean_email(value: str | None) -> str | None:
    value = (value or "").strip()
    if not value:
        return None
    if not is_email(value) or len(value) > 200:
        raise ValueError("Enter an e-mail address such as you@example.com.")
    return value


def _handle(value: str | None, hosts: set[str], pattern: re.Pattern[str], example: str) -> str | None:
    """A social handle, from `@name`, `name` or a profile URL on one of `hosts`."""
    value = (value or "").strip()
    if not value:
        return None
    if "/" in value or ("." in value and any(h in value for h in hosts)):
        parts = urlsplit(value if "://" in value else f"https://{value}")
        if (parts.hostname or "") not in hosts:
            raise ValueError(f"Enter a handle such as {example}.")
        value = parts.path.strip("/").split("/")[0]
    handle = value.lstrip("@").lower()
    if not pattern.match(handle):
        raise ValueError(f"Enter a handle such as {example}.")
    return handle


def clean_instagram(value: str | None) -> str | None:
    return _handle(value, INSTAGRAM_HOSTS, HANDLE_RE, "@atelier.moreau")


def clean_x(value: str | None) -> str | None:
    return _handle(value, X_HOSTS, re.compile(r"^[a-z0-9_]{1,15}$"), "@atelier_moreau")


def clean_tiktok(value: str | None) -> str | None:
    return _handle(value, TIKTOK_HOSTS, re.compile(r"^[a-z0-9._]{1,24}$"), "@atelier.moreau")


def _site_on(hosts: set[str]):
    def clean(value: str | None) -> str | None:
        site = clean_website(value)
        if site and (urlsplit(site).hostname or "").removeprefix("www.") not in hosts:
            raise ValueError("Paste the address of your page on that site.")
        return site

    return clean


# kind -> normaliser. The kind picks the logo and the action on the web side (web/src/lib/profile.ts).
CLEANERS = {
    "phone": clean_phone,
    "whatsapp": clean_phone,
    "email": clean_email,
    "website": clean_website,
    "instagram": clean_instagram,
    "x": clean_x,
    "tiktok": clean_tiktok,
    "facebook": _site_on({"facebook.com", "fb.com", "fb.me", "m.facebook.com"}),
    "youtube": _site_on({"youtube.com", "m.youtube.com", "youtu.be"}),
    "linkedin": _site_on({"linkedin.com", "fr.linkedin.com"}),
}


def clean_links(links: list[dict]) -> list[dict]:
    """The photographer's links, each `{"kind", "value"}`: unknown kinds are refused, empty values dropped."""
    out = []
    for link in links:
        kind, raw = link.get("kind"), link.get("value")
        if kind not in CLEANERS:
            raise ValueError("Unknown link type.")
        if raw is not None and (not isinstance(raw, str) or len(raw) > 400):
            raise ValueError("Invalid link.")
        value = CLEANERS[kind](raw)
        if value:
            out.append({"kind": kind, "value": value})
    if len(out) > LINKS_MAX:
        raise ValueError(f"At most {LINKS_MAX} links.")
    return out


def update_profile(user: User, fields: dict) -> dict:
    """Replace the name and the public profile (all fields at once: an empty one is removed)."""
    if user.role == Role.admin:
        raise ApiError(403, "forbidden", "The administrator has no public profile.")
    with session_scope() as db:
        row = db.get_one(User, user.id)
        row.name = fields["name"]
        row.bio = fields["bio"]
        row.links = fields["links"]
        db.flush()
        return serialize_user(row)


def public_profile(owner: User, avatar_url: str | None) -> dict | None:
    """What a guest sees of the photographer; `None` when they filled nothing in and have no photo.

    The e-mail address they sign in with is never part of it: an address only shows when it was typed
    as one of the links."""
    links = owner.links or []
    if not owner.bio and not links and not avatar_url:
        return None
    return {"name": owner.name, "avatar_url": avatar_url, "bio": owner.bio, "links": links}
