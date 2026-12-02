"""BlurHash encoder. The reference hashes are shared with the web decoder (web/src/lib/blurhash.test.ts)."""

import pytest
from PIL import Image

from erclair_worker.media import blurhash

# Same values in web/src/lib/blurhash.test.ts: change both or neither.
SOLID = "L7M}7u^3fQ^3}qoKfQoKfQfQfQfQ"  # 64x48, RGB (200, 120, 40)
RED_BLUE = "L~LZ}s|TsRJrsXn~jsa}fQfQfQfQ"  # 64x48, left half red, right half blue
CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz#$%*+,-.:;=?@[]^_{|}~"


def red_blue() -> Image.Image:
    img = Image.new("RGB", (64, 48), (0, 0, 255))
    img.paste((255, 0, 0), (0, 0, 32, 48))
    return img


def test_reference_hashes():
    assert blurhash.encode(Image.new("RGB", (64, 48), (200, 120, 40))) == SOLID
    assert blurhash.encode(red_blue()) == RED_BLUE


def test_shape_and_average_color():
    hash_ = blurhash.encode(Image.new("RGB", (64, 48), (200, 120, 40)))
    assert len(hash_) == 1 + 1 + 4 + 2 * (4 * 3 - 1)  # size flag, max AC, DC, 11 AC
    assert hash_[0] == "L"  # 4x3 components
    dc = 0
    for c in hash_[2:6]:  # DC is the average color: decode the 4 base83 digits back to RGB
        dc = dc * 83 + CHARS.index(c)
    assert (dc >> 16, (dc >> 8) & 255, dc & 255) == (200, 120, 40)


@pytest.mark.parametrize("mode", ["L", "RGBA", "CMYK", "P"])
def test_any_image_mode(mode):
    assert len(blurhash.encode(red_blue().convert(mode))) == 28


def test_single_component_has_no_ac():
    assert blurhash.encode(Image.new("RGB", (8, 8), (10, 20, 30)), 1, 1) == "00" + blurhash._base83(
        (10 << 16) + (20 << 8) + 30, 4
    )
