"""JPEG header parsing for profile photos."""

import pytest
from fakes import tiny_jpeg

from erclair_api.accounts.avatar import jpeg_size


@pytest.mark.parametrize("marker", [0xC0, 0xC2])  # baseline and progressive
def test_reads_the_frame_size(marker):
    assert jpeg_size(tiny_jpeg(512, 384, marker)) == (512, 384)


@pytest.mark.parametrize(
    "data", [b"", b"GIF89a" + b"\x00" * 30, b"\x89PNG\r\n\x1a\n" + b"\x00" * 30, b"\xff\xd8\xff"]
)
def test_rejects_what_is_not_a_jpeg(data):
    assert jpeg_size(data) is None


def test_rejects_a_jpeg_without_a_frame_header():
    assert jpeg_size(b"\xff\xd8\xff\xe0\x00\x04ab\xff\xda\x00\x02" + b"\x00" * 20) is None
