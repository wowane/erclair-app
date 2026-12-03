"""Camera metadata: parsing exiftool's JSON, and running exiftool safely."""

import base64
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from support import camera_jpeg, needs_exiftool

from erclair_worker.media import metadata

PARIS = ZoneInfo("Europe/Paris")


def test_parse_uses_offset_when_the_camera_writes_it():
    meta = metadata.parse(
        {
            "DateTimeOriginal": "2026:06:20 18:30:05",
            "SubSecTimeOriginal": "42",
            "OffsetTimeOriginal": "-04:00",
            "Make": "SONY",
            "Model": "ILCE-7M4 ",
            "LensModel": "FE 24-70mm F2.8 GM II",
            "FocalLength": 35,
            "FNumber": 2.8,
            "ExposureTime": 0.004,
            "ISO": 800,
            "Orientation": 6,
            "ImageSize": "7008 4672",
        },
        PARIS,
    )
    assert meta.taken_at == datetime(2026, 6, 20, 22, 30, 5, 420000, tzinfo=UTC)
    assert (meta.make, meta.model, meta.lens) == ("SONY", "ILCE-7M4", "FE 24-70mm F2.8 GM II")
    assert (meta.focal_length, meta.aperture, meta.exposure_time, meta.iso) == (35.0, 2.8, 0.004, 800)
    assert (meta.orientation, meta.width, meta.height) == (6, 7008, 4672)


def test_parse_falls_back_to_camera_timezone_and_ignores_junk():
    meta = metadata.parse(
        {
            "DateTimeOriginal": "2026:01:10 09:00:00",
            "LensModel": "----",
            "Lens": "Unknown (0)",
            "Orientation": 9,
        },
        PARIS,
    )
    assert meta.taken_at.utcoffset() == timedelta(hours=1)  # Paris in winter
    assert meta.lens is None and meta.orientation == 1
    assert metadata.parse({"DateTimeOriginal": "0000:00:00 00:00:00"}, PARIS).taken_at is None


@pytest.mark.parametrize(
    "tags, taken_at",
    [
        (
            {"CreateDate": "2026:07:01 12:00:00"},
            datetime(2026, 7, 1, 10, 0, tzinfo=UTC),
        ),  # fallback tag, CEST
        (
            {"DateTimeOriginal": "2026:07:01 12:00:00", "OffsetTimeOriginal": "+0530"},
            datetime(2026, 7, 1, 6, 30, tzinfo=UTC),
        ),
        ({"DateTimeOriginal": 20260701}, None),  # not a string
        ({}, None),
    ],
)
def test_capture_time(tags, taken_at):
    assert metadata.parse(tags, PARIS).taken_at == taken_at


@pytest.mark.parametrize(
    "value, size",
    [
        ("6000 4000", (6000, 4000)),
        ("6000x4000", (6000, 4000)),
        ("0 0", (None, None)),
        (None, (None, None)),
        ("big", (None, None)),
    ],
)
def test_image_size(value, size):
    meta = metadata.parse({"ImageSize": value}, PARIS)
    assert (meta.width, meta.height) == size


@pytest.mark.parametrize("value", [0, -1, "1/250", None, True, 1e12])
def test_exposure_settings_ignore_missing_or_absurd_values(value):
    tags = {"FocalLength": value, "FNumber": value, "ExposureTime": value, "ISO": value}
    meta = metadata.parse(tags, PARIS)
    assert (meta.focal_length, meta.aperture, meta.exposure_time, meta.iso) == (None, None, None, None)


def test_parse_cleans_camera_strings():
    meta = metadata.parse({"Make": "  NIKON   CORPORATION ", "Model": 42, "LensModel": "0 0 0"}, PARIS)
    assert meta.make == "NIKON CORPORATION" and meta.model is None and meta.lens is None


def test_parse_keeps_only_real_jpeg_previews_largest_first():
    small, large = b"\xff\xd8\xff" + b"a" * 10, b"\xff\xd8\xff" + b"b" * 100
    tags = {
        "PreviewImage": "base64:" + base64.b64encode(small).decode(),
        "JpgFromRaw": "base64:" + base64.b64encode(large).decode(),
        "OtherImage": "base64:" + base64.b64encode(b"not a jpeg").decode(),
        "ThumbnailImage": "base64:!!!",  # corrupt
    }
    assert metadata.parse(tags, PARIS).previews == [large, small]


def test_missing_exiftool_never_blocks_ingest(monkeypatch, caplog):
    monkeypatch.setattr(metadata, "EXIFTOOL", "/nonexistent/exiftool")
    assert not metadata.available()
    meta = metadata.read(camera_jpeg(64, 48), "DSC1.JPG", PARIS, previews=False)
    assert meta == metadata.Metadata()
    assert "exiftool failed on DSC1.JPG" in caplog.text


def test_exiftool_garbage_output_is_empty_metadata(monkeypatch, tmp_path):
    fake = tmp_path / "exiftool"
    fake.write_text("#!/bin/sh\necho 'not json'\n")
    fake.chmod(0o755)
    monkeypatch.setattr(metadata, "EXIFTOOL", str(fake))
    assert metadata.read(b"data", "DSC1.JPG", PARIS, previews=False) == metadata.Metadata()


@needs_exiftool
def test_read_a_camera_jpeg():
    meta = metadata.read(camera_jpeg(640, 480), "DSC1.JPG", PARIS, previews=False)
    assert (meta.make, meta.model, meta.orientation) == ("Sony", "ILCE-7M4", 6)
    assert meta.taken_at == datetime(2026, 11, 17, 10, 0, tzinfo=PARIS)
    assert (meta.focal_length, meta.aperture, meta.exposure_time, meta.iso) == (35.0, 2.8, 0.004, 800)
