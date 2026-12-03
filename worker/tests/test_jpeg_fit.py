"""Import limits: re-encode JPEGs above the photographer's preset, camera metadata kept byte for byte."""

import io

import pytest
from PIL import Image
from support import XMP, camera_jpeg

from erclair_worker.media.jpeg_fit import (
    MIN_LONG_EDGE,
    ImportLimits,
    _metadata_segments,
    _patch_exif_dimensions,
    _segments,
    fit_jpeg,
    thumbnail,
)


def test_original_kept_when_within_limits():
    data = camera_jpeg(800, 600, quality=70)
    assert fit_jpeg(data, ImportLimits()) is None
    assert fit_jpeg(data, ImportLimits(max_px=2048, max_bytes=10_000_000)) is None


def test_resizes_long_edge_and_respects_weight():
    data = camera_jpeg()
    out = fit_jpeg(data, ImportLimits(max_px=2048, max_bytes=1_000_000))
    assert out is not None
    assert len(out) <= 1_000_000
    img = Image.open(io.BytesIO(out))
    assert max(img.size) <= 2048
    assert img.size[0] > img.size[1]  # pixels are not rotated


def test_resize_only_keeps_exact_long_edge():
    out = fit_jpeg(camera_jpeg(), ImportLimits(max_px=1600))
    assert Image.open(io.BytesIO(out)).size == (1600, 1067)


def test_metadata_is_preserved():
    data = camera_jpeg()
    out = fit_jpeg(data, ImportLimits(max_px=1600, max_bytes=500_000))
    img = Image.open(io.BytesIO(out))

    exif = img.getexif()
    assert exif[0x010F] == "Sony" and exif[0x0110] == "ILCE-7M4" and exif[0x0112] == 6
    sub = exif.get_ifd(0x8769)
    assert sub[0x9003] == "2026:11:17 10:00:00"
    assert (sub[0xA002], sub[0xA003]) == img.size  # dimensions patched to the new size

    assert img.info["icc_profile"] == Image.open(io.BytesIO(data)).info["icc_profile"]
    assert XMP in out
    assert b"shot by test" in out


def test_mpf_is_dropped():
    data = camera_jpeg()
    out = fit_jpeg(data, ImportLimits(max_px=1600))
    markers = [seg[4:8] for marker, _, seg in _segments(out) if marker in (0xE0, 0xE2)]
    assert b"MPF\x00" not in markers
    # Every metadata segment except MPF comes from the camera file, in order.
    kept = [seg for seg in _metadata_segments(data) if seg[4:10] != b"Exif\x00\x00"]
    assert [seg for seg in _metadata_segments(out) if seg[4:10] != b"Exif\x00\x00"] == kept


def test_thumbnail_is_small_upright_and_metadata_free():
    data = camera_jpeg()  # 3000x2000, EXIF orientation 6 (portrait shot)
    thumb = thumbnail(data)
    img = Image.open(io.BytesIO(thumb))
    assert img.size[1] == 800 and img.size[0] in (533, 534)  # rotated upright, long edge 800
    assert len(thumb) < 250_000
    assert not img.getexif() and "icc_profile" not in img.info
    assert XMP not in thumb and b"Sony" not in thumb


def test_weight_limit_is_best_effort():
    """Noise does not compress: the smallest attempt is returned, never below MIN_LONG_EDGE."""
    out = fit_jpeg(camera_jpeg(), ImportLimits(max_bytes=1_000))
    assert len(out) > 1_000
    assert max(Image.open(io.BytesIO(out)).size) == MIN_LONG_EDGE


@pytest.mark.parametrize("mode", ["L", "CMYK"])
def test_other_color_modes_are_kept(mode):
    buf = io.BytesIO()
    Image.new(mode, (3000, 2000)).save(buf, "JPEG")
    out = fit_jpeg(buf.getvalue(), ImportLimits(max_px=1000))
    img = Image.open(io.BytesIO(out))
    assert img.mode == mode and img.size == (1000, 667)


@pytest.mark.parametrize(
    "data, error",
    [
        (b"GIF89a", "not a JPEG"),
        (b"\xff\xd8\x00\x00\x00\x00", "corrupt JPEG header"),
        (b"\xff\xd8", "no scan"),
    ],
)
def test_segments_reject_broken_headers(data, error):
    with pytest.raises(ValueError, match=error):
        list(_segments(data))


@pytest.mark.parametrize(
    "segment",
    [
        b"\xff\xe1\x00\x10Exif\x00\x00XX" + b"\x00" * 8,  # unknown byte order
        b"\xff\xe1\x00\x10Exif\x00\x00II*\x00\xff\xff\x00\x00",  # IFD offset out of range
    ],
)
def test_exif_patch_leaves_unexpected_data_untouched(segment):
    assert _patch_exif_dimensions(segment, 100, 100) == segment
