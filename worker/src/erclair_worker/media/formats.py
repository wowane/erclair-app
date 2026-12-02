"""File type detection: trust the bytes, not the extension.

Covers what modern cameras push over FTP: JPEG and the common RAW formats.
"""

_RAW_EXTENSIONS = {
    "arw",
    "srf",
    "sr2",  # Sony
    "cr2",
    "cr3",  # Canon
    "nef",
    "nrw",  # Nikon
    "raf",  # Fujifilm
    "orf",  # OM System / Olympus
    "rw2",  # Panasonic
    "pef",  # Pentax
    "srw",  # Samsung
    "dng",  # Adobe DNG (Leica, Pentax, Ricoh, phones…)
}

EXTENSIONS = {
    "jpg": "jpeg",
    "jpeg": "jpeg",
    **dict.fromkeys(_RAW_EXTENSIONS, "raw"),
}

# Bytes needed by family_from_magic().
MAGIC_LENGTH = 16

# WORKER_IMPORT_EXTENSIONS shorthand for every RAW extension above.
RAW = "raw"
DEFAULT_IMPORT = "jpg,jpeg,raw"


def extension(filename: str) -> str | None:
    """Lower-case extension without the dot, None when the name has none."""
    _, dot, ext = filename.rpartition(".")
    return ext.lower() if dot else None


def family_from_extension(filename: str) -> str | None:
    ext = extension(filename)
    return EXTENSIONS.get(ext) if ext else None


def parse_import_extensions(value: str) -> frozenset[str]:
    """`WORKER_IMPORT_EXTENSIONS`: the extensions to import, comma or space separated.

    `raw` stands for every supported RAW extension, so `jpg,jpeg` imports JPEG only and
    `jpg,jpeg,arw` adds Sony RAW. Empty means everything supported. Anything the worker cannot
    process is an error, so a typo stops the worker instead of silently dropping photos.
    """
    names = {n.strip().lstrip(".").lower() for n in value.replace(",", " ").split()}
    if not names:
        names = set(DEFAULT_IMPORT.split(","))
    chosen: set[str] = set()
    for name in names:
        if name == RAW:
            chosen |= _RAW_EXTENSIONS
        elif name in EXTENSIONS:
            chosen.add(name)
        else:
            choices = ", ".join([RAW, *sorted(EXTENSIONS)])
            raise ValueError(
                f"WORKER_IMPORT_EXTENSIONS: unsupported extension {name!r} (choose from {choices})"
            )
    return frozenset(chosen)


def describe_import_extensions(extensions: frozenset[str]) -> str:
    """The setting as a short list: JPEG extensions first, `raw` when every RAW extension is in."""
    jpeg = sorted(e for e in extensions if EXTENSIONS[e] == "jpeg")
    raw = [RAW] if extensions >= _RAW_EXTENSIONS else sorted(extensions & _RAW_EXTENSIONS)
    return ",".join(jpeg + raw)


def family_from_magic(head: bytes) -> str | None:
    if head[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if head[4:12] == b"ftypcrx ":  # Canon CR3 (ISO BMFF)
        return "raw"
    # TIFF-based RAW: ARW, CR2, NEF, DNG, PEF, SRW… (little or big endian)
    if head[:4] in (b"II*\x00", b"MM\x00*"):
        return "raw"
    if head[:4] in (b"IIRO", b"IIRS", b"MMOR"):  # Olympus ORF
        return "raw"
    if head[:4] == b"IIU\x00":  # Panasonic RW2
        return "raw"
    if head[:15] == b"FUJIFILMCCD-RAW":  # Fujifilm RAF
        return "raw"
    return None
