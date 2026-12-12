"""What an archive holds: pure functions of the album's photo rows.

The API describes an archive with the same rule (erclair_api/library/archives.py): sorted `<sha256>:<source>` lines
whose sha256 is the fingerprint. Both sides check one test vector.
"""

import hashlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime

KINDS = ("jpeg", "raw", "guest")
ORIGINAL, WEB = "original", "web"


@dataclass(frozen=True)
class Photo:
    sha256: str
    format: str  # jpeg | raw
    original_name: str
    s3_key: str
    thumb_key: str | None
    web_key: str | None
    sort_at: datetime
    size_bytes: int = 0


@dataclass(frozen=True)
class Entry:
    """One file of the archive: its name in the zip, the library object it copies, its date."""

    name: str
    key: str
    modified: datetime


def _stem(name: str) -> str:
    return name.rsplit(".", 1)[0].lower()


def selection(kind: str, photos: Sequence[Photo]) -> list[tuple[Photo, str]]:
    """The photos an archive of `kind` holds, each with the file it takes from them, in the given order.

    `jpeg` and `raw`: the originals of that format. `guest`: what guests may see (thumbnail built), never a RAW:
    JPEG originals, and the web size of a RAW unless a JPEG of the same name is in the album.
    """
    if kind in ("jpeg", "raw"):
        return [(p, ORIGINAL) for p in photos if p.format == kind]
    if kind != "guest":
        raise ValueError(f"unknown archive kind {kind!r}")
    viewable = [p for p in photos if p.thumb_key is not None]
    jpegs = {_stem(p.original_name) for p in viewable if p.format == "jpeg"}
    return [
        (p, ORIGINAL if p.format == "jpeg" else WEB)
        for p in viewable
        if p.format == "jpeg" or _stem(p.original_name) not in jpegs
    ]


def content(kind: str, photos: Sequence[Photo]) -> list[str]:
    return sorted(f"{p.sha256}:{source}" for p, source in selection(kind, photos))


def fingerprint(lines: Iterable[str]) -> str:
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def _safe(name: str) -> str:
    """A bare file name: no folder, nothing a zip tool could resolve outside its target."""
    name = name.replace("\\", "/").rsplit("/", 1)[-1].strip().lstrip(".")
    return name or "photo"


def unique_names(names: Iterable[str]) -> list[str]:
    """`DSC1.JPG`, `DSC1 (2).JPG`…: two cameras number their files alike, and file systems ignore case."""
    taken: set[str] = set()
    out = []
    for name in names:
        stem, dot, ext = _safe(name).rpartition(".")
        if not dot:
            stem, ext = ext, ""
        candidate, n = _safe(name), 1
        while candidate.lower() in taken:
            n += 1
            candidate = f"{stem} ({n}){dot}{ext}"
        taken.add(candidate.lower())
        out.append(candidate)
    return out


def entries(kind: str, photos: Sequence[Photo]) -> list[Entry]:
    """The archive's files, in the order of `photos` (capture time): originals keep their name, a web size is named
    after its RAW (`DSC2.jpg`)."""
    chosen = selection(kind, photos)
    names = unique_names(
        p.original_name if src == ORIGINAL else f"{p.original_name.rsplit('.', 1)[0]}.jpg"
        for p, src in chosen
    )
    return [
        Entry(name, p.s3_key if src == ORIGINAL else (p.web_key or p.thumb_key or ""), p.sort_at)
        for name, (p, src) in zip(names, chosen, strict=True)
    ]
