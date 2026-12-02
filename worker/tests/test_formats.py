import pytest

from erclair_worker.media.formats import (
    describe_import_extensions,
    family_from_extension,
    family_from_magic,
    parse_import_extensions,
)

PAD = b"\0" * 16


@pytest.mark.parametrize(
    "name,family",
    [
        ("DSC00001.JPG", "jpeg"),
        ("IMG_0001.jpeg", "jpeg"),
        ("DSC00001.HIF", None),  # HEIF is not supported
        ("IMG_0001.HEIC", None),
        ("DSC00001.ARW", "raw"),
        ("IMG_0001.CR3", "raw"),
        ("DSC_0001.NEF", "raw"),
        ("DSCF0001.RAF", "raw"),
        ("P1000001.RW2", "raw"),
        ("L1000001.DNG", "raw"),
        ("notes.txt", None),
        ("noext", None),
    ],
)
def test_extensions(name, family):
    assert family_from_extension(name) == family


@pytest.mark.parametrize(
    "head,family",
    [
        (b"\xff\xd8\xff\xe1", "jpeg"),
        (b"\0\0\0\x18ftypheix", None),  # HEIF is not supported
        (b"\0\0\0\x18ftypcrx ", "raw"),  # Canon CR3
        (b"II*\x00", "raw"),  # TIFF-based (ARW, NEF, CR2, DNG…)
        (b"MM\x00*", "raw"),
        (b"IIRO", "raw"),  # Olympus
        (b"IIU\x00", "raw"),  # Panasonic
        (b"FUJIFILMCCD-RAW 0201", "raw"),
        (b"GIF89a", None),
    ],
)
def test_magic(head, family):
    assert family_from_magic((head + PAD)[:20]) == family


def test_import_extensions_default_to_everything_supported():
    everything = parse_import_extensions("jpg,jpeg,raw")
    assert {"jpg", "jpeg", "arw", "cr3", "nef", "raf", "dng"} <= everything
    assert parse_import_extensions("") == parse_import_extensions("  ") == everything
    assert describe_import_extensions(everything) == "jpeg,jpg,raw"


@pytest.mark.parametrize(
    "value, extensions, described",
    [
        ("jpg,jpeg", {"jpg", "jpeg"}, "jpeg,jpg"),  # JPEG only
        (" JPG  .jpeg ", {"jpg", "jpeg"}, "jpeg,jpg"),  # spaces, case and dots tolerated
        ("jpg,ARW,cr3", {"jpg", "arw", "cr3"}, "jpg,arw,cr3"),
        ("raw", None, "raw"),  # RAW only
    ],
)
def test_import_extensions(value, extensions, described):
    parsed = parse_import_extensions(value)
    if extensions is not None:
        assert parsed == extensions
    assert describe_import_extensions(parsed) == described


@pytest.mark.parametrize("value", ["jpg,heic", "jpg;jpeg", "txt"])
def test_import_extensions_reject_what_the_worker_cannot_process(value):
    with pytest.raises(ValueError, match="WORKER_IMPORT_EXTENSIONS"):
        parse_import_extensions(value)
