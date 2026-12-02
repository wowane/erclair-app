"""What the instance calls itself and looks like (white label). Pure: no database, no Flask.

The defaults are erclair's own identity; `branding.py` reads what the admin changed.
"""

import json
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlsplit

from .themes import DEFAULT_THEME, ThemeColors

DEFAULT_NAME = "erclair"
MAX_NAME = 40
MAX_TAGLINE = 120
MAX_FOOTER_TEXT = 160
MAX_FOOTER_LINKS = 5
MAX_LINK_LABEL = 40
MAX_LINK_URL = 300
# Unicode categories that break a line or are no text at all. Everything else is kept: French copy needs its
# non-breaking spaces, and many emojis are joined by invisible characters.
_NOT_IN_A_LINE = ("Cc", "Cs", "Zl", "Zp")


@dataclass(frozen=True)
class FooterLink:
    label: str
    url: str


@dataclass(frozen=True)
class Brand:
    name: str = DEFAULT_NAME
    tagline: str = ""  # empty: the built-in one, in the instance's language
    theme: str = DEFAULT_THEME  # a preset's id, or "custom"
    colors: ThemeColors | None = None  # the admin's own, worn when the theme is "custom"
    footer_text: str = ""
    footer_links: tuple[FooterLink, ...] = ()
    signature: bool = True  # the "erclair" logo and link at the foot of pages and e-mails
    logo_name: bool = True  # write the name beside an uploaded logo
    # Paths on the web app (they change with the picture), None: the built-in symbol.
    logo: str | None = None
    logo_dark: str | None = None
    icon: str | None = None

    @property
    def own(self) -> bool:
        """The instance shows an identity of its own: erclair's pictures must not stand for it."""
        return self.name != DEFAULT_NAME or any((self.logo, self.logo_dark, self.icon))


ERCLAIR = Brand()  # the default identity


def check_line(limit: int):
    """One line of text, trimmed (empty: back to the default)."""

    def check(value: str) -> str:
        value = value.strip()
        if len(value) > limit:
            raise ValueError(f"At most {limit} characters.")
        if any(unicodedata.category(c) in _NOT_IN_A_LINE for c in value):
            raise ValueError("Use a single line of plain text.")
        return value

    return check


def _link_url(value: str) -> str:
    parts = urlsplit(value)
    web = parts.scheme in ("http", "https") and parts.netloc
    mail = parts.scheme == "mailto" and "@" in parts.path
    if (
        len(value) > MAX_LINK_URL
        or not (web or mail)
        or any(c.isspace() or not c.isprintable() for c in value)
    ):
        raise ValueError("Each link needs an address starting with https://, http:// or mailto:.")
    return value


def parse_links(value: str) -> tuple[FooterLink, ...]:
    """The footer links from their stored form, a JSON list of `{"label", "url"}`; ValueError otherwise."""
    if not value.strip():
        return ()
    try:
        items = json.loads(value)
    except json.JSONDecodeError as e:
        raise ValueError("Invalid list of links.") from e
    if not isinstance(items, list) or len(items) > MAX_FOOTER_LINKS:
        raise ValueError(f"At most {MAX_FOOTER_LINKS} links.")
    links = []
    for item in items:
        if not isinstance(item, dict) or not all(isinstance(item.get(k), str) for k in ("label", "url")):
            raise ValueError("Invalid list of links.")
        label = check_line(MAX_LINK_LABEL)(item["label"])
        if not label:
            raise ValueError("Each link needs a label.")
        links.append(FooterLink(label, _link_url(item["url"].strip())))
    return tuple(links)


def check_links(value: str) -> str:
    """The canonical stored form (empty: no link)."""
    links = parse_links(value)
    return json.dumps([{"label": x.label, "url": x.url} for x in links], ensure_ascii=False) if links else ""
