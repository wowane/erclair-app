"""BlurHash encoder (https://blurha.sh): a ~28-character placeholder painted before the thumbnail.

Small enough to compute in pure Python on a 32 px copy of the image; decoded in the browser
by web/src/lib/blurhash.ts.
"""

import math
from typing import cast

from PIL import Image

_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz#$%*+,-.:;=?@[]^_{|}~"
SAMPLE = 32


def _base83(value: int, length: int) -> str:
    return "".join(_CHARS[(value // 83 ** (length - i)) % 83] for i in range(1, length + 1))


def _to_linear(v: int) -> float:
    c = v / 255
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _to_srgb(v: float) -> int:
    c = max(0.0, min(1.0, v))
    return int(c * 12.92 * 255 + 0.5) if c <= 0.0031308 else int((1.055 * c ** (1 / 2.4) - 0.055) * 255 + 0.5)


def _sign_pow(v: float, exp: float) -> float:
    return math.copysign(abs(v) ** exp, v)


def encode(img: Image.Image, x_components: int = 4, y_components: int = 3) -> str:
    small = img.convert("RGB")
    small.thumbnail((SAMPLE, SAMPLE))
    w, h = small.size
    pixels = [
        tuple(_to_linear(c) for c in cast(tuple[int, ...], small.getpixel((x, y))))
        for y in range(h)
        for x in range(w)
    ]
    cos_x = [[math.cos(math.pi * i * x / w) for x in range(w)] for i in range(x_components)]
    cos_y = [[math.cos(math.pi * j * y / h) for y in range(h)] for j in range(y_components)]

    factors = []
    for j in range(y_components):
        for i in range(x_components):
            norm = (1 if i == 0 and j == 0 else 2) / (w * h)
            r = g = b = 0.0
            for y in range(h):
                cy = cos_y[j][y]
                row = y * w
                for x in range(w):
                    basis = cos_x[i][x] * cy
                    pr, pg, pb = pixels[row + x]
                    r += basis * pr
                    g += basis * pg
                    b += basis * pb
            factors.append((r * norm, g * norm, b * norm))

    dc, ac = factors[0], factors[1:]
    out = _base83((x_components - 1) + (y_components - 1) * 9, 1)
    if ac:
        actual_max = max(abs(c) for f in ac for c in f)
        quantised_max = max(0, min(82, int(actual_max * 166 - 0.5)))
        max_value = (quantised_max + 1) / 166
        out += _base83(quantised_max, 1)
    else:
        max_value = 1
        out += _base83(0, 1)
    out += _base83((_to_srgb(dc[0]) << 16) + (_to_srgb(dc[1]) << 8) + _to_srgb(dc[2]), 4)
    for f in ac:
        q = [max(0, min(18, math.floor(_sign_pow(c / max_value, 0.5) * 9 + 9.5))) for c in f]
        out += _base83(q[0] * 19 * 19 + q[1] * 19 + q[2], 2)
    return out
