"""Camera metadata and RAW embedded previews, read with exiftool (every brand, one tool).

exiftool runs on a temporary copy of the file (keeping its extension helps it pick the
right parser) and answers in JSON; with `-b`, binary tags such as embedded JPEG previews
come back base64-encoded. A missing or failing exiftool never blocks ingest: the photo is
stored with empty metadata (and JPEGs still get their thumbnails from Pillow).
"""

import base64
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone, tzinfo

log = logging.getLogger(__name__)

EXIFTOOL = os.environ.get("EXIFTOOL", "exiftool")
TIMEOUT_SECONDS = 60

TAGS = [
    "DateTimeOriginal",
    "SubSecTimeOriginal",
    "OffsetTimeOriginal",
    "CreateDate",
    "Make",
    "Model",
    "LensModel",
    "Lens",
    "FocalLength",
    "FNumber",
    "ExposureTime",
    "ISO",
    "Orientation",
    "ImageSize",
]
# Embedded JPEGs, largest wins: full-size (Nikon, Canon CR2, Panasonic), ~1.6k-6k previews
# (Sony, Canon CR3, Fujifilm, Olympus, DNG), and the tiny EXIF thumbnail as a last resort.
PREVIEW_TAGS = ["JpgFromRaw", "PreviewImage", "OtherImage", "ThumbnailImage"]


@dataclass
class Metadata:
    taken_at: datetime | None = None
    make: str | None = None
    model: str | None = None
    lens: str | None = None
    focal_length: float | None = None  # mm, as set on the lens (not the 35 mm equivalent)
    aperture: float | None = None  # f-number
    exposure_time: float | None = None  # seconds
    iso: int | None = None
    orientation: int = 1  # EXIF orientation, 1..8
    width: int | None = None  # sensor / file size, before orientation
    height: int | None = None
    previews: list[bytes] = field(default_factory=list)  # embedded JPEGs, largest first


def available() -> bool:
    return shutil.which(EXIFTOOL) is not None


def read(data: bytes, filename: str, camera_tz: tzinfo, previews: bool) -> Metadata:
    """Metadata of `data`; with `previews`, also the embedded JPEGs (RAW files)."""
    tags = run_exiftool(data, filename, TAGS + (PREVIEW_TAGS if previews else []))
    return parse(tags, camera_tz) if tags is not None else Metadata()


def run_exiftool(data: bytes, filename: str, tags: list[str]) -> dict | None:
    suffix = "." + filename.rsplit(".", 1)[-1] if "." in filename else ""
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix) as f:
            f.write(data)
            f.flush()
            out = subprocess.run(
                [EXIFTOOL, "-json", "-n", "-b", "-q", "-q", *(f"-{t}" for t in tags), f.name],
                capture_output=True,
                timeout=TIMEOUT_SECONDS,
                check=False,
            )
    except OSError, subprocess.TimeoutExpired:
        log.exception("exiftool failed on %s", filename)
        return None
    try:
        return json.loads(out.stdout)[0]
    except ValueError, IndexError:
        log.warning("exiftool returned nothing for %s: %s", filename, out.stderr[:200])
        return None


def parse(tags: dict, camera_tz: tzinfo) -> Metadata:
    width, height = _size(tags.get("ImageSize"))
    return Metadata(
        taken_at=_taken_at(tags, camera_tz),
        make=_text(tags.get("Make")),
        model=_text(tags.get("Model")),
        lens=_text(tags.get("LensModel")) or _text(tags.get("Lens")),
        focal_length=_positive(tags.get("FocalLength"), 10_000),
        aperture=_positive(tags.get("FNumber"), 1_000),
        exposure_time=_positive(tags.get("ExposureTime"), 100_000),
        iso=int(iso) if (iso := _positive(tags.get("ISO"), 10_000_000)) else None,
        orientation=o if isinstance(o := tags.get("Orientation"), int) and 1 <= o <= 8 else 1,
        width=width,
        height=height,
        previews=sorted((b for t in PREVIEW_TAGS if (b := _binary(tags.get(t)))), key=len, reverse=True),
    )


def _text(value) -> str | None:
    """Camera strings are often padded or placeholders ("----", "Unknown (0)")."""
    if not isinstance(value, str):
        return None
    value = " ".join(value.split())
    if not value or set(value) <= {"-", "0", " "} or value.lower().startswith("unknown"):
        return None
    return value[:200]


def _positive(value, limit: float) -> float | None:
    """Exposure settings come numeric with `-n`; 0 or absurd values mean "not recorded"."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if 0 < value <= limit else None


def _binary(value) -> bytes | None:
    if isinstance(value, str) and value.startswith("base64:"):
        try:
            data = base64.b64decode(value[len("base64:") :])
        except ValueError:
            return None
        return data if data[:3] == b"\xff\xd8\xff" else None
    return None


def _size(value) -> tuple[int | None, int | None]:
    m = re.fullmatch(r"\s*(\d+)\D+(\d+)\s*", str(value or ""))
    return (int(m[1]), int(m[2])) if m and int(m[1]) and int(m[2]) else (None, None)


_OFFSET = re.compile(r"([+-])(\d{2}):?(\d{2})")


def _taken_at(tags: dict, camera_tz: tzinfo) -> datetime | None:
    """DateTimeOriginal is the camera's local clock; OffsetTimeOriginal (recent bodies) gives

    its UTC offset, otherwise the camera is assumed to be set to `camera_tz`.
    """
    raw = tags.get("DateTimeOriginal") or tags.get("CreateDate")
    if not isinstance(raw, str):
        return None
    try:
        local = datetime.strptime(raw[:19], "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None  # "0000:00:00 00:00:00" and friends
    subsec = str(tags.get("SubSecTimeOriginal") or "")
    if subsec.isdigit():
        local = local.replace(microsecond=int(subsec[:6].ljust(6, "0")))
    m = _OFFSET.fullmatch(str(tags.get("OffsetTimeOriginal") or "").strip())
    if m:
        delta = timedelta(hours=int(m[2]), minutes=int(m[3]))
        return local.replace(tzinfo=timezone(delta if m[1] == "+" else -delta))
    return local.replace(tzinfo=camera_tz)
