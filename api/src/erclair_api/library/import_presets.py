"""Import presets: how the worker fits JPEGs before they reach the gallery.

The worker only reads `users.import_max_px` / `users.import_max_bytes` (NULL = no limit);
presets are an API concept, so new ones (or custom values later) need no worker change.
RAW files are always stored as uploaded.
"""

from dataclasses import dataclass

from ..db import session_scope
from ..db.models import User
from ..errors import ApiError

MB = 1024 * 1024


@dataclass(frozen=True)
class ImportPreset:
    id: str
    max_px: int | None
    max_bytes: int | None


PRESETS = (
    ImportPreset("original", None, None),
    ImportPreset("high", 3840, 4 * MB),
    ImportPreset("web", 2048, 1 * MB),
)
_BY_ID = {p.id: p for p in PRESETS}


def import_view(user: User) -> dict:
    current = next(
        (p.id for p in PRESETS if (p.max_px, p.max_bytes) == (user.import_max_px, user.import_max_bytes)),
        "custom",
    )
    return {
        "preset": current,
        "max_px": user.import_max_px,
        "max_bytes": user.import_max_bytes,
        "presets": [{"id": p.id, "max_px": p.max_px, "max_bytes": p.max_bytes} for p in PRESETS],
    }


def set_import_preset(user: User, preset_id: str) -> dict:
    preset = _BY_ID.get(preset_id)
    if preset is None:
        raise ApiError(400, "invalid_input", "Unknown import preset.", field="preset")
    with session_scope() as db:
        row = db.get_one(User, user.id)
        row.import_max_px, row.import_max_bytes = preset.max_px, preset.max_bytes
        db.flush()
        return import_view(row)
