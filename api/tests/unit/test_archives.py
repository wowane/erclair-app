"""What an album archive holds, and the fingerprint the worker computes too."""

from types import SimpleNamespace

import pytest

from erclair_api.db.models import ArchiveKind, PhotoFormat
from erclair_api.library import archives


def photo(sha: str, fmt: PhotoFormat, name: str, thumb: bool = True):
    return SimpleNamespace(
        sha256=sha, format=fmt, original_name=name, thumb_key="t" if thumb else None, size_bytes=100
    )


# A JPEG, its RAW twin, a RAW-only shot and a JPEG still waiting for its thumbnail.
# worker/tests/test_archives.py checks the same vector.
VECTOR = [
    photo("a" * 64, PhotoFormat.jpeg, "DSC1.JPG"),
    photo("b" * 64, PhotoFormat.raw, "DSC1.ARW"),
    photo("c" * 64, PhotoFormat.raw, "DSC2.ARW"),
    photo("d" * 64, PhotoFormat.jpeg, "DSC3.JPG", thumb=False),
]
FINGERPRINTS = {
    ArchiveKind.jpeg: "2a8e07a31b2624bee9a1c6bb832c005e9d21ece6aca3a0f134596999cb4a4ee5",
    ArchiveKind.raw: "21a905a932c3e8d79ef8d4682727577b4972451b9d6f830602a570a12700d99d",
    ArchiveKind.guest: "dd9b3dd1095754494b2f50010360b15e0447d4c9c647361e58690a6e597ad69f",
}


@pytest.mark.parametrize("kind", list(ArchiveKind))
def test_the_fingerprint_the_worker_computes(kind):
    assert archives.fingerprint(archives.content(kind, VECTOR)) == FINGERPRINTS[kind]


def test_the_photographer_gets_every_original_of_the_format():
    assert archives.content(ArchiveKind.jpeg, VECTOR) == [f"{'a' * 64}:original", f"{'d' * 64}:original"]
    assert archives.content(ArchiveKind.raw, VECTOR) == [f"{'b' * 64}:original", f"{'c' * 64}:original"]


def test_guests_never_get_a_raw_only_the_web_size_of_raw_only_shots():
    assert archives.content(ArchiveKind.guest, VECTOR) == [f"{'a' * 64}:original", f"{'c' * 64}:web"]


def test_twins_are_matched_whatever_the_case():
    photos = [photo("a" * 64, PhotoFormat.jpeg, "dsc1.jpg"), photo("b" * 64, PhotoFormat.raw, "DSC1.arw")]
    assert archives.content(ArchiveKind.guest, photos) == [f"{'a' * 64}:original"]


def test_an_empty_album_has_nothing_to_archive():
    assert archives.content(ArchiveKind.raw, VECTOR[:1]) == []


@pytest.mark.parametrize(
    ("kind", "name"),
    [
        (ArchiveKind.jpeg, "Mariage Léa & Tom - JPEG.zip"),
        (ArchiveKind.raw, "Mariage Léa & Tom - RAW.zip"),
        (ArchiveKind.guest, "Mariage Léa & Tom.zip"),
    ],
)
def test_archive_names_carry_the_album_and_the_format(kind, name):
    assert archives.archive_name(" Mariage Léa & Tom ", kind) == name
