"""Derive step: thumbnails, web size, display size and blurhash; RAW previews when exiftool is installed."""

import io
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from PIL import Image
from support import camera_jpeg, fake_raw, needs_exiftool

from erclair_worker.media.derive import derive

PARIS = ZoneInfo("Europe/Paris")


def jpeg(size=(1600, 1067), color=(30, 90, 60)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "JPEG")
    return buf.getvalue()


def test_jpeg_derivatives_are_upright_and_clean():
    d = derive(camera_jpeg(3000, 2000), "jpeg", "DSC1.JPG", PARIS)
    assert d.ok and d.blurhash and (d.width, d.height) == (2000, 3000)
    thumb, web = Image.open(io.BytesIO(d.thumb)), Image.open(io.BytesIO(d.web))
    assert thumb.size == (533, 800) and web.size == (1067, 1600)  # orientation 6 applied
    assert not thumb.getexif() and not web.getexif() and "icc_profile" not in web.info


def test_small_jpeg_has_no_web_size():
    d = derive(camera_jpeg(600, 400), "jpeg", "small.jpg", PARIS)
    assert d.ok and d.web is None


def test_corrupt_jpeg_fails_softly():
    d = derive(b"\xff\xd8\xff\xe0" + b"\x00" * 100, "jpeg", "DSC1.JPG", PARIS)
    assert not d.ok and d.thumb is None and d.blurhash is None


def test_undecodable_raw_fails_softly():
    d = derive(b"II*\x00" + b"\x00" * 100, "raw", "DSC1.ARW", PARIS)
    assert not d.ok and d.thumb is None


@needs_exiftool
@pytest.mark.parametrize("brand, ext", [("sony", "ARW"), ("nikon", "NEF"), ("canon", "CR2"), ("dng", "DNG")])
def test_raw_preview_and_metadata(brand, ext):
    shot = datetime(2026, 11, 17, 14, 5, 0)
    raw = fake_raw().build(jpeg(), brand, orientation=8, taken_at=shot)

    d = derive(raw, "raw", f"DSC1.{ext}", PARIS)
    assert d.ok and d.blurhash
    assert d.meta.taken_at == shot.replace(tzinfo=PARIS)
    assert d.meta.model and d.meta.lens
    assert d.meta.focal_length and d.meta.aperture and d.meta.exposure_time and d.meta.iso
    assert (d.width, d.height) == (4000, 6000)  # sensor 6000x4000, rotated by orientation 8
    assert Image.open(io.BytesIO(d.web)).size == (1067, 1600)


@needs_exiftool
def test_raw_with_a_broken_preview_fails_softly():
    raw = fake_raw().build(b"\xff\xd8\xff" + b"\x00" * 200, "sony")  # JPEG magic, garbage inside
    d = derive(raw, "raw", "DSC1.ARW", PARIS)
    assert not d.ok and d.meta.model == "ILCE-7M4"  # metadata still recorded
    assert (d.width, d.height) == (6000, 4000)
