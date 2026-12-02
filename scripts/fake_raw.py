#!/usr/bin/env python3
"""Build a small TIFF-based "RAW" file around a real JPEG, for local tests (stdlib only).

Real Sony ARW, Nikon NEF, Canon CR2 and DNG files are TIFF containers holding the sensor
data plus JPEG previews. This fake keeps the parts erclair reads: Make, Model, Orientation,
sensor size, capture time, lens, exposure settings, and the JPEG as embedded preview. No sensor data.

Usage: scripts/fake_raw.py <preview.jpg> <out> <brand: sony|nikon|canon|dng> [orientation]
"""

from __future__ import annotations

import os
import struct
import sys
from datetime import datetime

BRANDS = {
    #         endian, Make,                Model,          Lens
    "sony": ("<", "SONY", "ILCE-7M4", "FE 24-70mm F2.8 GM II"),
    "nikon": (">", "NIKON CORPORATION", "NIKON Z 6_2", "NIKKOR Z 24-70mm f/2.8 S"),
    "canon": ("<", "Canon", "Canon EOS R6", "RF24-105mm F4 L IS USM"),
    "dng": ("<", "LEICA CAMERA AG", "LEICA Q2", "SUMMILUX 1:1.7/28 ASPH."),
}
# Exposure: shutter (num, den) in seconds, f-number (num, den), ISO, focal length in mm.
EXPOSURE = {
    "sony": ((1, 250), (28, 10), 800, 35),
    "nikon": ((1, 200), (28, 10), 1600, 70),
    "canon": ((1, 125), (4, 1), 3200, 50),
    "dng": ((1, 500), (17, 10), 200, 28),
}
ASCII, SHORT, LONG, RATIONAL = 2, 3, 4, 5


def build(preview: bytes, brand: str, orientation: int = 1, taken_at: datetime | None = None) -> bytes:
    endian, make, model, lens = BRANDS[brand]
    shutter, fnumber, iso, focal = EXPOSURE[brand]
    taken_at = taken_at or datetime.now()
    out = bytearray(b"II*\x00" if endian == "<" else b"MM\x00*")
    out += struct.pack(endian + "I", 8)

    def ifd(entries: list[tuple[int, int, object]], next_ifd: bool) -> tuple[int, list[int]]:
        """Append an IFD; returns its offset and the offsets of each LONG value slot (to patch)."""
        start, slots, blobs = len(out), [], []
        out.extend(struct.pack(endian + "H", len(entries)))
        for tag, typ, value in sorted(entries, key=lambda e: e[0]):
            if typ == RATIONAL:  # 8 bytes: always stored out of line
                out.extend(struct.pack(endian + "HHI", tag, typ, 1))
                blobs.append((len(out), struct.pack(endian + "II", *value)))
                out.extend(b"\x00" * 4)
            elif typ == ASCII:
                data = value.encode() + b"\x00"
                out.extend(struct.pack(endian + "HHI", tag, typ, len(data)))
                if len(data) <= 4:
                    out.extend(data.ljust(4, b"\x00"))
                else:
                    blobs.append((len(out), data))
                    out.extend(b"\x00" * 4)
            else:
                out.extend(struct.pack(endian + "HHI", tag, typ, 1))
                slots.append(len(out))
                out.extend(
                    struct.pack(
                        endian + ("HH" if typ == SHORT else "I"), *((value, 0) if typ == SHORT else (value,))
                    )
                )
        next_slot = len(out)
        out.extend(b"\x00" * 4)
        for slot, data in blobs:
            struct.pack_into(endian + "I", out, slot, len(out))
            out.extend(data + (b"\x00" if len(data) % 2 else b""))
        return start, [*slots, next_slot] if next_ifd else slots

    patch = lambda slot, value: struct.pack_into(endian + "I", out, slot, value)  # noqa: E731

    _, slots0 = ifd(
        [
            (0x0100, LONG, 6000),
            (0x0101, LONG, 4000),  # sensor size
            (0x010F, ASCII, make),
            (0x0110, ASCII, model),
            (0x0112, SHORT, orientation),
            (0x8769, LONG, 0),  # Exif IFD, patched below
        ],
        next_ifd=True,
    )
    exif_at, _ = ifd(
        [
            (0x829A, RATIONAL, shutter),  # ExposureTime
            (0x829D, RATIONAL, fnumber),  # FNumber
            (0x8827, SHORT, iso),  # ISO
            (0x9003, ASCII, taken_at.strftime("%Y:%m:%d %H:%M:%S")),  # DateTimeOriginal
            (0x920A, RATIONAL, (focal, 1)),  # FocalLength
            (0xA434, ASCII, lens),  # LensModel
        ],
        next_ifd=False,
    )
    patch(slots0[-2], exif_at)  # slots: width, height, orientation, exif, next IFD
    ifd1_at, slots1 = ifd([(0x0201, LONG, 0), (0x0202, LONG, len(preview))], next_ifd=False)
    patch(slots0[-1], ifd1_at)
    patch(slots1[0], len(out))
    out += preview
    return bytes(out)


if __name__ == "__main__":
    src, dst, brand = sys.argv[1:4]
    orientation = int(sys.argv[4]) if len(sys.argv) > 4 else 1
    with open(src, "rb") as f:
        data = build(f.read(), brand, orientation)
    with open(dst, "wb") as f:
        f.write(data + os.urandom(64))  # unique bytes per upload, like a new shot
