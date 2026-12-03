"""Fit JPEGs to the photographer's import limits (long edge in pixels, maximum weight).

Metadata is kept byte for byte: every APPn and COM segment of the camera file (EXIF, XMP,
IPTC, ICC profile…) is copied into the re-encoded file. Only two things change:
- the EXIF PixelXDimension / PixelYDimension tags are patched in place to the new size;
- the MPF segment (pointers to preview images appended after the original's EOI) is dropped,
  since those previews are not part of the re-encoded file.

Pixels are never rotated, so the EXIF Orientation tag stays valid.
RAW files are never touched: they are stored as uploaded.
"""

import io
import struct
from dataclasses import dataclass

from PIL import Image, ImageOps

# Medium-format bodies reach ~100 MP; Pillow's default bomb guard stops at ~89 MP.
Image.MAX_IMAGE_PIXELS = 250_000_000

QUALITIES = (92, 88, 84, 80, 75, 70, 65, 60)
SHRINK_STEP = 0.85
MIN_LONG_EDGE = 640

_SOI = b"\xff\xd8"
_SOS = 0xDA
_COM = 0xFE
_EXIF_HEADER = b"Exif\x00\x00"
_MPF_HEADER = b"MPF\x00"
_TAG_EXIF_IFD = 0x8769
_TAG_PIXEL_X = 0xA002
_TAG_PIXEL_Y = 0xA003


@dataclass(frozen=True)
class ImportLimits:
    max_px: int | None = None
    max_bytes: int | None = None

    @property
    def active(self) -> bool:
        return bool(self.max_px or self.max_bytes)

    def accepts(self, width: int, height: int, size: int) -> bool:
        return (not self.max_px or max(width, height) <= self.max_px) and (
            not self.max_bytes or size <= self.max_bytes
        )


def fit_jpeg(data: bytes, limits: ImportLimits) -> bytes | None:
    """Return a re-encoded JPEG within `limits`, or None when the original already fits.

    Best effort on weight: if even the smallest attempt is too heavy, it is returned anyway.
    """
    if not limits.active:
        return None
    img = Image.open(io.BytesIO(data))
    width, height = img.size
    if limits.accepts(width, height, len(data)):
        return None

    metadata = _metadata_segments(data)
    long_edge = min(max(width, height), limits.max_px or max(width, height))
    # Let the JPEG decoder downscale by a power of two when possible (much faster, less memory).
    img.draft(img.mode, _box(width, height, long_edge))
    img = img.convert(img.mode if img.mode in ("RGB", "L", "CMYK") else "RGB")

    best = None
    while True:
        resized = img.resize(_box(width, height, long_edge), Image.Resampling.LANCZOS, reducing_gap=3.0)
        for quality in QUALITIES if limits.max_bytes else QUALITIES[:1]:
            out = _encode(resized, quality, metadata)
            if best is None or len(out) < len(best):
                best = out
            if not limits.max_bytes or len(out) <= limits.max_bytes:
                return out
        if long_edge <= MIN_LONG_EDGE:
            return best
        long_edge = max(MIN_LONG_EDGE, int(long_edge * SHRINK_STEP))


def _box(width: int, height: int, long_edge: int) -> tuple[int, int]:
    scale = long_edge / max(width, height)
    return max(1, round(width * scale)), max(1, round(height * scale))


def _encode(img: Image.Image, quality: int, metadata: list[bytes]) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality, optimize=True)
    encoded = buf.getvalue()
    # Drop Pillow's own APPn/COM segments (JFIF header) and put the camera's back.
    body_start = next(off for marker, off, _ in _segments(encoded) if not _is_metadata(marker))
    w, h = img.size
    patched = [_patch_exif_dimensions(s, w, h) if _is_exif(s) else s for s in metadata]
    return _SOI + b"".join(patched) + encoded[body_start:]


def _segments(data: bytes):
    """Yield (marker, offset, segment bytes) for the header segments, up to the scan."""
    if data[:2] != _SOI:
        raise ValueError("not a JPEG")
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            raise ValueError("corrupt JPEG header")
        marker = data[i + 1]
        if marker == 0xFF:  # fill byte
            i += 1
            continue
        if marker == _SOS:
            yield marker, i, b""
            return
        length = struct.unpack(">H", data[i + 2 : i + 4])[0]
        yield marker, i, data[i : i + 2 + length]
        i += 2 + length
    raise ValueError("JPEG has no scan")


def _is_metadata(marker: int) -> bool:
    return 0xE0 <= marker <= 0xEF or marker == _COM


def _is_exif(segment: bytes) -> bool:
    return segment[1] == 0xE1 and segment[4:10] == _EXIF_HEADER


def _metadata_segments(data: bytes) -> list[bytes]:
    return [
        seg
        for marker, _, seg in _segments(data)
        if _is_metadata(marker) and not (marker == 0xE2 and seg[4:8] == _MPF_HEADER)
    ]


def _patch_exif_dimensions(segment: bytes, width: int, height: int) -> bytes:
    """Rewrite PixelXDimension / PixelYDimension in place; leave anything unexpected untouched."""
    seg = bytearray(segment)
    base = 10  # FFE1 + length (2) + "Exif\0\0"
    try:
        endian = {b"II": "<", b"MM": ">"}[bytes(seg[base : base + 2])]

        def u16(off):
            return struct.unpack_from(endian + "H", seg, base + off)[0]

        def u32(off):
            return struct.unpack_from(endian + "I", seg, base + off)[0]

        def entries(ifd):
            for n in range(u16(ifd)):
                yield ifd + 2 + 12 * n

        exif_ifd = next((u32(e + 8) for e in entries(u32(4)) if u16(e) == _TAG_EXIF_IFD), None)
        if exif_ifd is None:
            return segment
        for e in entries(exif_ifd):
            tag, typ, count = u16(e), u16(e + 2), u32(e + 4)
            if tag not in (_TAG_PIXEL_X, _TAG_PIXEL_Y) or count != 1:
                continue
            value = width if tag == _TAG_PIXEL_X else height
            if typ == 3 and value <= 0xFFFF:
                struct.pack_into(endian + "H", seg, base + e + 8, value)
            elif typ == 4:
                struct.pack_into(endian + "I", seg, base + e + 8, value)
    except KeyError, struct.error:
        return segment
    return bytes(seg)


THUMB_LONG_EDGE = 800  # ~2-column mobile grid at 3x density
THUMB_QUALITY = 78
WEB_LONG_EDGE = 1600  # full-screen viewer
WEB_QUALITY = 82

# EXIF orientation -> Pillow transpose (same table as ImageOps.exif_transpose).
_TRANSPOSE = {
    2: Image.Transpose.FLIP_LEFT_RIGHT,
    3: Image.Transpose.ROTATE_180,
    4: Image.Transpose.FLIP_TOP_BOTTOM,
    5: Image.Transpose.TRANSPOSE,
    6: Image.Transpose.ROTATE_270,
    7: Image.Transpose.TRANSVERSE,
    8: Image.Transpose.ROTATE_90,
}


def upright(data: bytes, orientation: int | None = None) -> Image.Image:
    """Decode a JPEG with its pixels upright, downscaled early (draft) to at most the web size.

    `orientation` None reads the JPEG's own EXIF tag; RAW previews pass the RAW file's tag,
    since the embedded JPEG is stored in sensor orientation.
    """
    img = Image.open(io.BytesIO(data))
    img.draft("RGB", _box(*img.size, min(WEB_LONG_EDGE, max(img.size))))
    if orientation is None:
        img = ImageOps.exif_transpose(img)
    elif orientation in _TRANSPOSE:
        img = img.transpose(_TRANSPOSE[orientation])
    return img.convert("RGB")


def render(img: Image.Image, long_edge: int, quality: int) -> bytes:
    """A derivative JPEG: no metadata at all (no GPS leaking), progressive so it paints early."""
    img = img.copy()
    img.thumbnail((long_edge, long_edge), Image.Resampling.LANCZOS, reducing_gap=3.0)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
    return buf.getvalue()


def thumbnail(data: bytes) -> bytes:
    """Small JPEG for gallery grids (orientation applied, no metadata)."""
    return render(upright(data), THUMB_LONG_EDGE, THUMB_QUALITY)
