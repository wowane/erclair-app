"""Writing a .zip straight into an S3 multipart upload: no local file, memory bounded by one part.

Photos are stored as they are (JPEG and RAW are compressed already): `ZIP_STORED`, ZIP64 for files or archives above
4 GiB. Sizes are known before each file is written (S3 gives them), so the headers carry them.
"""

import zipfile
from collections.abc import Callable, Iterable, Iterator
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from .content import Entry

MiB = 1024 * 1024
PART_SIZE = 16 * MiB  # S3 allows 10,000 parts: `part_size_for` grows it for very large albums
MAX_PARTS = 10_000
ZIP_EPOCH = datetime(1980, 1, 1, tzinfo=UTC)  # a zip cannot date a file earlier


def part_size_for(expected_bytes: int) -> int:
    """A part size that fits `expected_bytes` (with room to spare) in S3's 10,000 parts, in whole MiB."""
    needed = -(-expected_bytes * 2 // MAX_PARTS)
    return max(PART_SIZE, -(-needed // MiB) * MiB)


class MultipartUpload:
    """A write-only file object uploading to `key` in parts. `complete` once written, `abort` on any failure."""

    def __init__(self, s3, bucket: str, key: str, part_size: int = PART_SIZE):
        self.s3, self.bucket, self.key, self.part_size = s3, bucket, key, part_size
        self.upload_id = s3.create_multipart_upload(Bucket=bucket, Key=key, ContentType="application/zip")[
            "UploadId"
        ]
        self.parts: list[dict] = []
        self.buffer = bytearray()
        self.size = 0

    def write(self, data) -> int:
        self.buffer += data
        self.size += len(data)
        while len(self.buffer) >= self.part_size:
            self._send(bytes(self.buffer[: self.part_size]))
            del self.buffer[: self.part_size]
        return len(data)

    def flush(self) -> None:
        pass  # parts leave as they fill up

    def _send(self, body: bytes) -> None:
        number = len(self.parts) + 1
        answer = self.s3.upload_part(
            Bucket=self.bucket, Key=self.key, UploadId=self.upload_id, PartNumber=number, Body=body
        )
        self.parts.append({"ETag": answer["ETag"], "PartNumber": number})

    def complete(self) -> int:
        """Send what is left and assemble the object; returns its size."""
        if self.buffer or not self.parts:  # the last part may be small; an empty upload still needs one
            self._send(bytes(self.buffer))
            self.buffer.clear()
        self.s3.complete_multipart_upload(
            Bucket=self.bucket, Key=self.key, UploadId=self.upload_id, MultipartUpload={"Parts": self.parts}
        )
        return self.size

    def abort(self) -> None:
        self.s3.abort_multipart_upload(Bucket=self.bucket, Key=self.key, UploadId=self.upload_id)


def zip_time(at: datetime, tz: ZoneInfo) -> tuple[int, int, int, int, int, int]:
    """A zip date: local time without zone (what unzip tools show), never before 1980."""
    local = max(at, ZIP_EPOCH).astimezone(tz)
    return (local.year, local.month, local.day, local.hour, local.minute, local.second)


def write_zip(
    out,
    files: Iterable[Entry],
    read: Callable[[str], tuple[int, Iterator[bytes]]],
    tz: ZoneInfo,
    on_file: Callable[[int], None] = lambda done: None,
) -> int:
    """Write `files` as a zip into `out`; `read(key)` gives a library object's size and chunks. `on_file` hears
    the count after each file (it may raise to stop). Returns how many files were written."""
    done = 0
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
        for entry in files:
            size, chunks = read(entry.key)
            info = zipfile.ZipInfo(entry.name, date_time=zip_time(entry.modified, tz))
            info.compress_type = zipfile.ZIP_STORED
            info.file_size = size
            info.external_attr = 0o644 << 16
            with archive.open(info, "w") as dest:
                for chunk in chunks:
                    dest.write(chunk)
            done += 1
            on_file(done)
    return done
