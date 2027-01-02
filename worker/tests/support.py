"""Shared test helpers: realistic camera files and in-memory S3 / SFTPGo / Postgres for the worker loop.

The fakes answer exactly the calls the worker makes. The real S3, SFTPGo and Postgres (and the SQL
against the API's schema) run in the e2e suite (e2e/).
"""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import struct
from datetime import datetime
from pathlib import Path
from types import ModuleType

import pytest
from PIL import Image, ImageCms
from PIL.TiffImagePlugin import IFDRational

from erclair_worker.ingest_area import IngestArea

ROOT = Path(__file__).resolve().parents[2]
XMP = b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF/></x:xmpmeta>'

needs_exiftool = pytest.mark.skipif(
    shutil.which("exiftool") is None and not os.environ.get("CI"),  # CI must run them
    reason="exiftool not installed (brew install exiftool)",
)


def camera_jpeg(width=3000, height=2000, quality=95) -> bytes:
    """A heavy JPEG carrying EXIF, XMP, an ICC profile, a comment and an MPF segment."""
    img = Image.frombytes("RGB", (width // 4, height // 4), os.urandom(width * height * 3 // 16))
    img = img.resize((width, height), Image.Resampling.NEAREST)
    exif = Image.Exif()
    exif[0x010F] = "Sony"  # Make
    exif[0x0110] = "ILCE-7M4"  # Model
    exif[0x0112] = 6  # Orientation: rotate 90 CW
    exif.get_ifd(0x8769).update(
        {
            0x9003: "2026:11:17 10:00:00",  # DateTimeOriginal
            0x829A: IFDRational(1, 250),  # ExposureTime
            0x829D: IFDRational(28, 10),  # FNumber
            0x8827: 800,  # ISO
            0x920A: IFDRational(35, 1),  # FocalLength
            0xA002: width,
            0xA003: height,
        }
    )
    icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    buf = io.BytesIO()
    img.save(
        buf, "JPEG", quality=quality, exif=exif.tobytes(), icc_profile=icc, xmp=XMP, comment=b"shot by test"
    )
    data = buf.getvalue()
    mpf = b"MPF\x00" + b"\x00" * 20
    return data[:2] + b"\xff\xe2" + struct.pack(">H", len(mpf) + 2) + mpf + data[2:]


def fake_raw() -> ModuleType:
    """scripts/fake_raw.py: TIFF-based RAW files with an embedded JPEG preview (same as `make camera`)."""
    spec = importlib.util.spec_from_file_location("fake_raw", ROOT / "scripts" / "fake_raw.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# -- S3 ----------------------------------------------------------------------------


class Body:
    def __init__(self, data: bytes):
        self.data = data

    def iter_chunks(self, size):
        for i in range(0, len(self.data), size):
            yield self.data[i : i + size]

    def read(self):
        return self.data


class ClientError(Exception):
    pass


class NoSuchKey(ClientError):
    pass


LIBRARY_BUCKET = "bucket-library"


class FakeS3:
    """The library bucket, in a dict: every call must name it and a `library/` key (or the fake fails the test)."""

    class exceptions:
        ClientError = ClientError
        NoSuchKey = NoSuchKey

    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.content_types: dict[str, str | None] = {}
        # Multipart uploads (album archives): parts kept until completed, dropped when aborted.
        self.uploads: dict[str, tuple[str, dict[int, bytes]]] = {}
        self.aborted: list[str] = []

    @staticmethod
    def check(bucket: str, key: str) -> None:
        assert bucket == LIBRARY_BUCKET and key.startswith("library/"), f"{bucket}/{key}"

    def get_object(self, Bucket, Key):
        self.check(Bucket, Key)
        if Key not in self.objects:
            raise NoSuchKey(Key)
        return {"Body": Body(self.objects[Key]), "ContentLength": len(self.objects[Key])}

    def head_object(self, Bucket, Key):
        self.check(Bucket, Key)
        if Key not in self.objects:
            raise ClientError("404")  # no body, so never a NoSuchKey
        return {"ContentLength": len(self.objects[Key])}

    def put_object(self, Bucket, Key, Body, ContentType=None):
        self.check(Bucket, Key)
        self.objects[Key] = Body
        self.content_types[Key] = ContentType

    def delete_object(self, Bucket, Key):
        self.check(Bucket, Key)
        del self.objects[Key]

    def create_multipart_upload(self, Bucket, Key, ContentType=None):
        self.check(Bucket, Key)
        upload_id = f"upload-{len(self.uploads) + len(self.aborted) + 1}"
        self.uploads[upload_id] = (Key, {})
        self.content_types[Key] = ContentType
        return {"UploadId": upload_id}

    def upload_part(self, Bucket, Key, UploadId, PartNumber, Body):
        self.check(Bucket, Key)
        assert self.uploads[UploadId][0] == Key
        self.uploads[UploadId][1][PartNumber] = Body
        return {"ETag": f'"{UploadId}-{PartNumber}"'}

    def complete_multipart_upload(self, Bucket, Key, UploadId, MultipartUpload):
        self.check(Bucket, Key)
        key, parts = self.uploads.pop(UploadId)
        numbers = [p["PartNumber"] for p in MultipartUpload["Parts"]]
        assert key == Key and numbers == sorted(parts) == list(range(1, len(parts) + 1))
        for number, body in parts.items():  # S3: every part but the last is at least 5 MiB
            assert number == len(parts) or len(body) >= 5 * 1024 * 1024
        self.objects[Key] = b"".join(parts[n] for n in numbers)

    def abort_multipart_upload(self, Bucket, Key, UploadId):
        self.check(Bucket, Key)
        self.uploads.pop(UploadId)
        self.aborted.append(Key)

    def keys(self, prefix: str) -> list[str]:
        return sorted(k for k in self.objects if k.startswith(prefix))


# -- SFTPGo ------------------------------------------------------------------------

DIRECTORY = 1 << 31


class Reply:
    def __init__(self, status: int, body=None, content: bytes = b""):
        self.status_code = status
        self.body = body
        self.content = content
        self.text = "" if body is None else json.dumps(body)

    def json(self):
        return self.body

    def iter_content(self, size):
        for i in range(0, len(self.content), size):
            yield self.content[i : i + size]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeSFTPGo:
    """SFTPGo's user API over files in a dict, standing in for the `requests.Session` of an `IngestArea`.

    Paths are written without their leading slash ("ingest/ana/DSC1.JPG"). It answers as SFTPGo 2.7 does:
    404 on a missing source or target folder, 500 on a folder that already exists.
    """

    PASSWORD = "service-password"

    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.modified: dict[str, datetime] = {}
        self.dirs: set[str] = {""}
        self.calls: list[tuple[str, str, str]] = []  # (method, endpoint, path)
        self.tokens = 0
        self.rejected_tokens: set[str] = set()

    # -- what the tests do ---------------------------------------------------------
    def upload(self, path: str, data: bytes, at: datetime) -> None:
        """What a camera leaves behind when its transfer is over (a trailing slash: an empty folder)."""
        self._add_dirs(path.rstrip("/") if path.endswith("/") else path.rpartition("/")[0])
        if not path.endswith("/"):
            self.files[path] = data
            self.modified[path] = at.replace(microsecond=0)  # listings carry whole seconds

    def keys(self, prefix: str) -> list[str]:
        return sorted(p for p in self.files if p.startswith(prefix))

    def _add_dirs(self, folder: str) -> None:
        while folder:
            self.dirs.add(folder)
            folder = folder.rpartition("/")[0]

    # -- the HTTP side -------------------------------------------------------------
    def get(self, url, auth, timeout):
        assert url.endswith("/api/v2/user/token")
        if auth[1] != self.PASSWORD:
            return Reply(401, {"message": "invalid credentials"})
        self.tokens += 1
        return Reply(200, {"access_token": f"token-{self.tokens}"})

    def request(self, method, url, headers, timeout, params, stream=False):
        endpoint = url.split("/api/v2/user/")[1]
        path = params["path"].strip("/")
        self.calls.append((method, endpoint, path))
        if headers["Authorization"].removeprefix("Bearer ") in self.rejected_tokens:
            return Reply(401, {"message": "token expired"})
        if (method, endpoint) == ("GET", "dirs"):
            return self._list(path)
        if (method, endpoint) == ("POST", "dirs"):
            if path in self.dirs:
                return Reply(500, {"error": "failure"})
            self._add_dirs(path)
            return Reply(201)
        if (method, endpoint) == ("POST", "file-actions/move"):
            target = params["target"].strip("/")
            if path not in self.files or target.rpartition("/")[0] not in self.dirs:
                return Reply(404, {"error": "file does not exist"})
            self.files[target] = self.files.pop(path)
            self.modified[target] = self.modified.pop(path)
            return Reply(200)
        assert endpoint == "files"
        if path not in self.files:
            return Reply(404, {"error": "file does not exist"})
        if method == "GET":
            return Reply(200, content=self.files[path])
        assert method == "DELETE"
        del self.files[path], self.modified[path]
        return Reply(200)

    def _list(self, folder: str) -> Reply:
        if folder not in self.dirs:
            return Reply(404, {"error": "file does not exist"})
        prefix = f"{folder}/" if folder else ""
        entries = []
        for d in sorted(self.dirs):
            if d and d.rpartition("/")[0] == folder:
                entries.append({"name": d.rpartition("/")[2], "mode": DIRECTORY | 0o755})
        for p, data in sorted(self.files.items()):
            if p.rpartition("/")[0] == folder:
                entry = {
                    "name": p[len(prefix) :],
                    "mode": 0o644,
                    "last_modified": self.modified[p].isoformat(),
                }
                entries.append({**entry, **({"size": len(data)} if data else {})})
        return Reply(200, entries)


def ingest_area(server: FakeSFTPGo) -> IngestArea:
    area = IngestArea("http://sftpgo.test", "erclair-service", FakeSFTPGo.PASSWORD)
    area.http = server
    return area


# -- Postgres ----------------------------------------------------------------------


class Result:
    def __init__(self, row=None, rows=()):
        self.row, self.rows = row, list(rows)

    def fetchone(self):
        return self.row

    def fetchall(self):
        return self.rows


class FakeDB:
    """Answers the worker's queries from a dict of users keyed by FTP username.

    photos:  INSERT params, in order (user_id, name, ftp_path, s3_key, format, size, sha, album_id, received_at)
    derived: photo id -> UPDATE params (status, thumb, web, blurhash, taken_at, make, model, lens,
             focal, aperture, exposure, iso, w, h, id)
    status:  photo id -> current status
    deleted: photo ids whose row is gone (the UPDATE matches nothing)
    events:  import log rows: dicts of the INSERT columns, unique per (user_id, ftp_path, received_at)
    instances: worker_instances rows by id: (version, config, started_at); `beats` counts upserts
    """

    def __init__(self, users):
        self.users = users
        self.photos: list[tuple] = []
        self.derived: dict[str, tuple] = {}
        self.status: dict[str, str] = {}
        self.backlog: list[tuple] = []  # rows returned by the backfill query
        self.deleted: set[str] = set()  # photo ids deleted by the photographer (API)
        self.events: list[dict] = []
        self.instances: dict[str, tuple] = {}
        self.beats = 0
        self.saved_timezone: tuple[str] | None = None  # instance_settings.camera_timezone, as a row

    def execute(self, sql, params):
        sql = " ".join(sql.split())
        if "FROM users" in sql:
            return Result(self.users.get(params[0]))
        if "FROM instance_settings" in sql:
            return Result(self.saved_timezone)
        if sql.startswith("INSERT INTO photos"):
            if any(p[0] == params[0] and p[6] == params[6] for p in self.photos):
                return Result(None)  # ON CONFLICT DO NOTHING
            self.photos.append(params)
            photo_id = f"p{len(self.photos)}"
            self.status[photo_id] = "processing"
            return Result((photo_id,))
        if sql.startswith("SELECT id FROM photos WHERE user_id"):
            ids = [f"p{i}" for i, p in enumerate(self.photos, 1) if p[0] == params[0] and p[6] == params[1]]
            return Result((ids[0],) if ids else None)
        if sql.startswith("SELECT 1 FROM photos WHERE id"):
            return Result((1,) if params[0] in self.status and params[0] not in self.deleted else None)
        if sql.startswith("INSERT INTO import_events"):
            cols = ("user_id", "received_at", "file_name", "ftp_path", "size_bytes", "outcome")
            event = dict(zip((*cols, "reason", "stored_bytes", "photo_id"), params, strict=True))
            key = (event["user_id"], event["ftp_path"], event["received_at"])
            if all((e["user_id"], e["ftp_path"], e["received_at"]) != key for e in self.events):
                self.events.append(event)
            return Result()
        if sql.startswith("SELECT id, user_id, s3_key") and "status = 'processing'" in sql:
            return Result(rows=self.backlog[: params[0]])
        if sql.startswith("UPDATE photos SET status = 'failed'"):
            self.status[params[0]] = "failed"
            return Result()
        if sql.startswith("UPDATE photos SET status = %s"):
            if params[-1] in self.deleted:
                return Result(None)
            self.derived[params[-1]] = params
            self.status[params[-1]] = params[0]
            return Result((params[-1],))
        if sql.startswith("INSERT INTO worker_instances"):
            self.instances[params[0]] = (params[1], params[2].obj, params[3])
            self.beats += 1
            return Result()
        if sql.startswith("DELETE FROM worker_instances WHERE id ="):
            self.instances.pop(params[0], None)
            return Result()
        if sql.startswith("DELETE FROM worker_instances WHERE last_seen_at"):
            return Result()
        raise AssertionError(f"unexpected query: {sql}")

    @contextlib.contextmanager
    def transaction(self):
        yield

    def close(self):
        pass
