"""The colours an admin can pick: preset themes, or three colours of their own. Pure.

The presets are written in `web/src/lib/themes.json`; `themes.json` beside this file is its copy (`make themes`,
checked by `web/src/lib/themes.test.ts`). An e-mail needs little of them, since a mail client reads no stylesheet
variable. The thresholds of a custom choice are repeated in `web/src/lib/palette.ts` and checked by the same test.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class MailColors:
    brand: str  # headings, the verification code
    button: str  # a dark fill, white text on it (custom templates)
    link: str
    page: str  # around the card of the built-in message
    ink: str  # its text
    muted: str  # its secondary text
    line: str  # its rules
    accent: str  # its call to action
    accent_text: str  # the text on the call to action


CUSTOM_THEME = "custom"  # the admin's own colours (setting `theme_colors`)

MIN_BRAND_CONTRAST = 6.0  # white text on the main colour
MIN_ACCENT_CONTRAST = 4.5  # the accent on the main colour
MAX_BACKGROUND_CONTRAST = 1.25  # the page background stays light: at most this contrast with white
# The greys of an e-mail in custom colours: three colours say nothing about secondary text and rules.
_MAIL_MUTED, _MAIL_LINE = "#55555e", "#dcdce1"


def _mail_colors(theme: dict) -> MailColors:
    """The main colour everywhere, unless the theme says otherwise for its e-mails."""
    palette = theme["palette"]
    brand = palette["brand"]
    colours = {
        "brand": brand,
        "button": brand,
        "link": brand,
        "page": palette["bg-soft"],
        "ink": palette["ink"],
        "muted": palette["muted"],
        "line": palette["line"],
        "accent": palette["accent"],
        "accent_text": palette["ink"],
    }
    return MailColors(**{**colours, **theme.get("mail", {})})


_PRESETS = json.loads(Path(__file__).with_name("themes.json").read_text(encoding="utf-8"))
THEMES: dict[str, MailColors] = {theme["id"]: _mail_colors(theme) for theme in _PRESETS}
DEFAULT_THEME: str = _PRESETS[0]["id"]


@dataclass(frozen=True)
class ThemeColors:
    brand: str
    accent: str
    background: str


def contrast(a: str, b: str) -> float:
    """WCAG contrast ratio of two `#rrggbb` colours."""

    def luminance(colour: str) -> float:
        channels = (int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5))
        r, g, bl = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
        return 0.2126 * r + 0.7152 * g + 0.0722 * bl

    low, high = sorted((luminance(a), luminance(b)))
    return (high + 0.05) / (low + 0.05)


def parse_colors(value: str) -> ThemeColors | None:
    """The stored form, `#brand #accent #background` (None when empty); ValueError when unusable or illegible."""
    if not value.strip():
        return None
    parts = value.lower().split()
    if len(parts) != 3 or not all(re.fullmatch(r"#[0-9a-f]{6}", p) for p in parts):
        raise ValueError("Give three colours such as #1f4e68 #f0d9a8 #eef2f4.")
    brand, accent, background = parts
    if contrast(brand, "#ffffff") < MIN_BRAND_CONTRAST:
        raise ValueError("The main colour is too light: white text must stay readable on it.")
    if contrast(accent, brand) < MIN_ACCENT_CONTRAST:
        raise ValueError("The accent colour is too close to the main colour.")
    if contrast(background, "#ffffff") > MAX_BACKGROUND_CONTRAST:
        raise ValueError("The background must stay light.")
    return ThemeColors(brand, accent, background)


def check_colors(value: str) -> str:
    colors = parse_colors(value)
    return f"{colors.brand} {colors.accent} {colors.background}" if colors else ""


def mail_colors(theme: str, colors: ThemeColors | None) -> MailColors:
    if theme == CUSTOM_THEME and colors:
        return MailColors(
            brand=colors.brand,
            button=colors.brand,
            link=colors.brand,
            page=colors.background,
            ink=colors.brand,
            muted=_MAIL_MUTED,
            line=_MAIL_LINE,
            accent=colors.accent,
            accent_text=colors.brand,
        )
    return THEMES.get(theme, THEMES[DEFAULT_THEME])
