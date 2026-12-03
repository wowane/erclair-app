"""Derive step: from one stored photo, everything the gallery needs.

    derive(data, family, filename, camera_tz) -> Derived

Pure function of the photo's bytes (no S3, no DB) so it can be replayed, tested, and later
run as its own job.

- JPEG: pixels decoded with Pillow, orientation from its own EXIF.
- RAW: never decoded; the largest JPEG the camera embedded is used instead (full size on
  Nikon / Canon CR2 / Panasonic, 1.6k-6k on Sony / Canon CR3 / Fujifilm / Olympus), with
  the RAW file's orientation.
Outputs: 800 px thumbnail, 1600 px web size (both without metadata), blurhash, display
size, and camera metadata (capture time, body, lens, exposure settings).
"""

import io
import logging
from dataclasses import dataclass, field
from datetime import tzinfo

from PIL import Image

from . import blurhash, metadata
from .jpeg_fit import THUMB_LONG_EDGE, THUMB_QUALITY, WEB_LONG_EDGE, WEB_QUALITY, render, upright
from .metadata import Metadata

log = logging.getLogger(__name__)

_SWAPS_AXES = {5, 6, 7, 8}


@dataclass
class Derived:
    meta: Metadata = field(default_factory=Metadata)
    thumb: bytes | None = None
    web: bytes | None = None
    blurhash: str | None = None
    width: int | None = None  # display size, orientation applied
    height: int | None = None

    @property
    def ok(self) -> bool:
        return self.thumb is not None


def derive(data: bytes, family: str, filename: str, camera_tz: tzinfo) -> Derived:
    meta = metadata.read(data, filename, camera_tz, previews=family == "raw")
    out = Derived(meta=meta)
    try:
        if family == "jpeg":
            img = upright(data)
            out.width, out.height = _jpeg_size(data)
        else:
            img = _raw_preview(meta, filename)
            if meta.width and meta.height:
                swap = meta.orientation in _SWAPS_AXES
                out.width, out.height = (meta.height, meta.width) if swap else (meta.width, meta.height)
            elif img is not None:
                out.width, out.height = img.size
    except Exception:
        log.exception("could not decode %s", filename)
        img = None
    if img is None:
        return out
    out.thumb = render(img, THUMB_LONG_EDGE, THUMB_QUALITY)
    out.web = render(img, WEB_LONG_EDGE, WEB_QUALITY) if max(img.size) > THUMB_LONG_EDGE else None
    out.blurhash = blurhash.encode(img)
    return out


def _jpeg_size(data: bytes) -> tuple[int, int]:
    """Full-resolution size with orientation applied (upright() may have decoded a draft)."""
    img = Image.open(io.BytesIO(data))
    w, h = img.size
    return (h, w) if img.getexif().get(0x0112) in _SWAPS_AXES else (w, h)


def _raw_preview(meta: Metadata, filename: str) -> Image.Image | None:
    for preview in meta.previews:  # largest first; skip any that does not decode
        try:
            return upright(preview, meta.orientation)
        except Exception:
            log.warning("unreadable embedded preview in %s (%d bytes)", filename, len(preview))
    log.warning("no usable embedded preview in %s", filename)
    return None
