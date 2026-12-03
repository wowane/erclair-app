"""The instance's identity as it is now: the admin's settings and pictures over erclair's defaults."""

from dataclasses import asdict, dataclass

from ..errors import ApiError
from . import images, settings
from .brand import DEFAULT_NAME, Brand, parse_links
from .themes import CUSTOM_THEME, DEFAULT_THEME, parse_colors

PATH = "/api/public/instance/assets"


@dataclass(frozen=True)
class Slot:
    key: str  # in instance_settings
    max_px: tuple[int, int]
    max_bytes: int = 512 * 1024


# The browser fits the chosen file into these boxes and sends a PNG (web/src/lib/brandImage.ts).
SLOTS = {
    "logo": Slot("brand_logo", (1024, 320)),
    "logo-dark": Slot("brand_logo_dark", (1024, 320)),
    "icon": Slot("brand_icon", (512, 512)),
}


def current() -> Brand:
    values = settings.values(
        "brand_name",
        "brand_tagline",
        "theme",
        "theme_colors",
        "footer_text",
        "footer_links",
        "footer_signature",
        "brand_logo_name",
    )
    found = images.versions(tuple(s.key for s in SLOTS.values()))
    paths = {name: f"{PATH}/{name}?v={found[s.key]}" if s.key in found else None for name, s in SLOTS.items()}
    colors = parse_colors(values["theme_colors"])
    theme = values["theme"]
    if theme == CUSTOM_THEME and colors is None:
        theme = DEFAULT_THEME
    return Brand(
        name=values["brand_name"] or DEFAULT_NAME,
        tagline=values["brand_tagline"],
        theme=theme,
        colors=colors,
        footer_text=values["footer_text"],
        footer_links=parse_links(values["footer_links"]),
        signature=values["footer_signature"] == "true",
        logo_name=values["brand_logo_name"] == "true",
        logo=paths["logo"],
        logo_dark=paths["logo-dark"],
        icon=paths["icon"],
    )


def view(brand: Brand | None = None) -> dict:
    """The public JSON form: everything in it is shown to visitors."""
    return asdict(brand or current())


def _slot(name: str) -> Slot:
    if name not in SLOTS:
        raise ApiError(404, "not_found", "No such image.")
    return SLOTS[name]


def asset(name: str) -> tuple[bytes, str]:
    found = images.load(_slot(name).key)
    if found is None:
        raise ApiError(404, "not_found", "No such image.")
    return found


def _invalid(message: str) -> ApiError:
    return ApiError(400, "invalid_image", message, field="image")


def set_asset(name: str, encoded: str) -> dict:
    slot = _slot(name)
    data = images.decode(
        encoded, invalid=_invalid, types=("image/png",), max_bytes=slot.max_bytes, max_px=slot.max_px
    )
    images.save(slot.key, data)
    return view()


def reset_asset(name: str) -> dict:
    images.delete(_slot(name).key)
    return view()
