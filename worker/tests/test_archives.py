"""Album archives: what they hold, the zip they become, and the builder that writes and expires them."""

import contextlib
import io
import threading
import zipfile
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import psycopg
import pytest
from support import LIBRARY_BUCKET, FakeS3, Result

from erclair_worker.archives import archiver as archiver_module
from erclair_worker.archives import content
from erclair_worker.archives.archiver import Archiver, archive_key
from erclair_worker.archives.zipstream import (
    PART_SIZE,
    MiB,
    MultipartUpload,
    part_size_for,
    write_zip,
    zip_time,
)
from erclair_worker.settings import Settings

PARIS = ZoneInfo("Europe/Paris")
USER, ALBUM = "u1", "al1"


def photo(
    sha: str, fmt: str, name: str, thumb: bool = True, web: bool = True, hour: int = 10
) -> content.Photo:
    ext = "jpg" if fmt == "jpeg" else name.rsplit(".", 1)[1].lower()
    return content.Photo(
        sha256=sha,
        format=fmt,
        original_name=name,
        s3_key=f"library/{USER}/originals/{sha[:2]}/{sha}.{ext}",
        thumb_key=f"library/{USER}/thumbs/{sha[:2]}/{sha}.jpg" if thumb else None,
        web_key=f"library/{USER}/web/{sha[:2]}/{sha}.jpg" if thumb and web else None,
        sort_at=datetime(2026, 11, 17, hour, 0, tzinfo=UTC),
        size_bytes=100,
    )


# A JPEG, its RAW twin, a RAW-only shot and a JPEG still waiting for its thumbnail.
# api/tests/unit/test_archives.py checks the same vector.
VECTOR = [
    photo("a" * 64, "jpeg", "DSC1.JPG"),
    photo("b" * 64, "raw", "DSC1.ARW"),
    photo("c" * 64, "raw", "DSC2.ARW"),
    photo("d" * 64, "jpeg", "DSC3.JPG", thumb=False),
]
FINGERPRINTS = {
    "jpeg": "2a8e07a31b2624bee9a1c6bb832c005e9d21ece6aca3a0f134596999cb4a4ee5",
    "raw": "21a905a932c3e8d79ef8d4682727577b4972451b9d6f830602a570a12700d99d",
    "guest": "dd9b3dd1095754494b2f50010360b15e0447d4c9c647361e58690a6e597ad69f",
}


# -- content ----------------------------------------------------------------------------


@pytest.mark.parametrize("kind", content.KINDS)
def test_the_fingerprint_the_api_computes(kind):
    assert content.fingerprint(content.content(kind, VECTOR)) == FINGERPRINTS[kind]


def test_photographer_archives_hold_every_original_of_their_format():
    assert [p.original_name for p, _ in content.selection("jpeg", VECTOR)] == ["DSC1.JPG", "DSC3.JPG"]
    assert [p.original_name for p, _ in content.selection("raw", VECTOR)] == ["DSC1.ARW", "DSC2.ARW"]
    assert {source for _, source in content.selection("raw", VECTOR)} == {content.ORIGINAL}


def test_guests_never_get_a_raw_only_its_web_size_when_no_jpeg_twin_exists():
    chosen = [(p.original_name, source) for p, source in content.selection("guest", VECTOR)]
    # DSC1.ARW: its JPEG is there. DSC3.JPG: guests cannot see it yet.
    assert chosen == [("DSC1.JPG", "original"), ("DSC2.ARW", "web")]
    files = content.entries("guest", VECTOR)
    assert [(f.name, f.key.split("/")[2]) for f in files] == [("DSC1.JPG", "originals"), ("DSC2.jpg", "web")]
    assert all("/originals/" not in f.key or f.key.endswith(".jpg") for f in files)


def test_a_raw_without_web_size_falls_back_to_its_thumbnail_like_the_guest_page():
    files = content.entries("guest", [photo("e" * 64, "raw", "DSC9.NEF", web=False)])
    assert [(f.name, f.key.split("/")[2]) for f in files] == [("DSC9.jpg", "thumbs")]


def test_twins_are_matched_whatever_the_case_of_their_names():
    photos = [photo("a" * 64, "jpeg", "dsc1.jpg"), photo("b" * 64, "raw", "DSC1.ARW")]
    assert [p.original_name for p, _ in content.selection("guest", photos)] == ["dsc1.jpg"]


def test_unknown_kind_is_refused():
    with pytest.raises(ValueError):
        content.selection("tiff", VECTOR)


def test_names_are_made_unique_ignoring_case_and_keep_their_extension():
    assert content.unique_names(["DSC1.JPG", "dsc1.jpg", "DSC1.JPG", "README", "README"]) == [
        "DSC1.JPG",
        "dsc1 (2).jpg",
        "DSC1 (3).JPG",
        "README",
        "README (2)",
    ]


@pytest.mark.parametrize(
    ("name", "safe"),
    [
        ("../../etc/passwd", "passwd"),
        ("DCIM\\100\\DSC1.JPG", "DSC1.JPG"),
        (".hidden.JPG", "hidden.JPG"),
        ("", "photo"),
    ],
)
def test_names_never_leave_the_archive_folder(name, safe):
    assert content.unique_names([name]) == [safe]


# -- zip --------------------------------------------------------------------------------


class Sink:
    def __init__(self):
        self.data = bytearray()

    def write(self, data) -> int:
        self.data += data
        return len(data)

    def flush(self) -> None:
        pass


def test_write_zip_stores_files_unchanged_with_their_local_capture_time():
    objects = {"k1": b"\xff\xd8" + b"x" * 5000, "k2": b"II*\x00raw"}
    files = [
        content.Entry("DSC1.JPG", "k1", datetime(2026, 11, 17, 9, 30, tzinfo=UTC)),
        content.Entry("DSC2.ARW", "k2", datetime(1970, 1, 1, tzinfo=UTC)),
    ]
    seen = []
    sink = Sink()  # write-only, like a multipart upload: no seek, no tell
    count = write_zip(sink, files, lambda k: (len(objects[k]), iter([objects[k]])), PARIS, seen.append)
    archive = zipfile.ZipFile(io.BytesIO(bytes(sink.data)))
    assert count == 2 and seen == [1, 2] and archive.testzip() is None
    first, second = archive.infolist()
    assert (first.filename, first.compress_type, first.date_time) == (
        "DSC1.JPG",
        zipfile.ZIP_STORED,
        (2026, 11, 17, 10, 30, 0),
    )
    assert second.date_time == (1980, 1, 1, 1, 0, 0)  # the zip epoch, in Paris
    assert archive.read("DSC1.JPG") == objects["k1"] and archive.read("DSC2.ARW") == objects["k2"]


def test_zip_time_never_goes_before_1980():
    assert zip_time(datetime(1960, 5, 1, tzinfo=UTC), ZoneInfo("UTC")) == (1980, 1, 1, 0, 0, 0)


def test_part_size_keeps_the_largest_albums_within_s3s_part_limit():
    assert part_size_for(0) == PART_SIZE
    big = 400 * 1024 * MiB  # 400 GiB
    size = part_size_for(big)
    assert size % MiB == 0 and big * 2 / size <= 10_000


def test_multipart_upload_sends_full_parts_then_the_rest():
    s3 = FakeS3()
    upload = MultipartUpload(s3, LIBRARY_BUCKET, "library/u/archives/a/f.zip", part_size=5 * MiB)
    for _ in range(11):
        upload.write(b"z" * MiB)
    assert upload.complete() == 11 * MiB
    assert s3.objects["library/u/archives/a/f.zip"] == b"z" * 11 * MiB
    assert s3.content_types["library/u/archives/a/f.zip"] == "application/zip"


def test_an_empty_upload_still_completes():
    s3 = FakeS3()
    upload = MultipartUpload(s3, LIBRARY_BUCKET, "library/u/archives/a/empty.zip")
    assert upload.complete() == 0 and s3.objects["library/u/archives/a/empty.zip"] == b""


def test_an_aborted_upload_leaves_nothing():
    s3 = FakeS3()
    upload = MultipartUpload(s3, LIBRARY_BUCKET, "library/u/archives/a/f.zip")
    upload.write(b"partial")
    upload.abort()
    assert s3.objects == {} and s3.uploads == {} and s3.aborted == ["library/u/archives/a/f.zip"]


# -- the builder ------------------------------------------------------------------------


class ArchiveDB:
    """The builder's queries against `album_archives` and `photos`, answered from dicts.

    archives: id -> row dict (album_id, user_id, kind, status, due, s3_key, fingerprint, size_bytes, file_count,
              done_files, age_days)
    photos:   album id -> [(Photo, status)]
    """

    def __init__(self):
        self.archives: dict[str, dict] = {}
        self.photos: dict[str, list[tuple[content.Photo, str]]] = {}
        self.vanish_on_ready: set[str] = set()  # rows deleted (album deleted) while being built
        # Rows the API is deleting (expiry): seen until then, except by a query that locks them, which waits.
        self.expiring: set[str] = set()
        self.in_transaction = False
        self.lost = False

    @contextlib.contextmanager
    def transaction(self):
        self.in_transaction = True
        try:
            yield
        finally:
            self.in_transaction = False

    def add(self, archive_id: str, kind: str, **fields) -> dict:
        row = {
            "album_id": ALBUM,
            "user_id": USER,
            "kind": kind,
            "status": "pending",
            "due": True,
            "s3_key": None,
            "fingerprint": None,
            "size_bytes": None,
            "file_count": None,
            "done_files": 0,
            "age_days": 0,
            **fields,
        }
        self.archives[archive_id] = row
        return row

    def execute(self, sql, params):
        if self.lost:
            raise psycopg.OperationalError("server closed the connection")
        sql = " ".join(sql.split())
        rows = self.archives
        if sql.startswith("UPDATE album_archives SET status = 'pending' WHERE status = 'building'"):
            for row in rows.values():
                if row["status"] == "building":
                    row["status"] = "pending"
            return Result()
        if sql.startswith("DELETE FROM album_archives"):
            doomed = [
                i for i, r in rows.items() if r["status"] in ("ready", "failed") and r["age_days"] > params[0]
            ]
            return Result(rows=[(rows.pop(i)["s3_key"],) for i in doomed])
        if sql.startswith("SELECT 1 FROM album_archives WHERE s3_key"):
            return Result((1,) if any(r["s3_key"] == params[0] for r in rows.values()) else None)
        if sql.startswith("UPDATE album_archives SET status = 'building'"):
            for archive_id, r in rows.items():
                busy = any(s == "processing" for _, s in self.photos.get(r["album_id"], []))
                if r["status"] == "pending" and r["due"] and not busy:
                    r.update(status="building", done_files=0)
                    return Result((archive_id, r["album_id"], r["user_id"], r["kind"], r["s3_key"]))
            return Result(None)
        if sql.startswith("SELECT sha256, format"):
            ordered = sorted(self.photos.get(params[0], []), key=lambda ps: ps[0].sort_at)
            return Result(
                rows=[
                    (
                        p.sha256,
                        p.format,
                        p.original_name,
                        p.s3_key,
                        p.thumb_key,
                        p.web_key,
                        p.sort_at,
                        p.size_bytes,
                    )
                    for p, _ in ordered
                ]
            )
        if sql.startswith("SELECT id, size_bytes FROM album_archives"):
            if self.in_transaction and sql.endswith("ORDER BY kind FOR UPDATE"):
                for archive_id in self.expiring:
                    rows.pop(archive_id, None)
            return Result(
                rows=[
                    (i, r["size_bytes"])
                    for i, r in rows.items()
                    if i == params[1] or (r["status"] == "ready" and r["s3_key"] == params[2])
                ]
            )
        if sql.startswith("UPDATE album_archives SET file_count"):
            rows[params[1]].update(file_count=params[0], done_files=0)
            return Result()
        if sql.startswith("UPDATE album_archives SET done_files"):
            rows[params[1]]["done_files"] = params[0]
            return Result()
        if sql.startswith("UPDATE album_archives SET status = 'ready'"):
            archive_id = params[-1]
            if archive_id in self.vanish_on_ready:
                rows.pop(archive_id, None)
            row = rows.get(archive_id)
            if row is None or row["status"] != "building":
                return Result(None)
            keys = ("fingerprint", "s3_key", "size_bytes", "file_count", "done_files")
            row.update(dict(zip(keys, params[:5], strict=True)), status="ready", age_days=0)
            return Result((archive_id,))
        for status in ("pending", "failed"):
            if sql.startswith(f"UPDATE album_archives SET status = '{status}' WHERE id"):
                if params[0] in rows and rows[params[0]]["status"] == "building":
                    rows[params[0]]["status"] = status
                return Result()
        raise AssertionError(f"unexpected query: {sql}")

    def close(self):
        pass


@pytest.fixture
def s3() -> FakeS3:
    return FakeS3()


@pytest.fixture
def db() -> ArchiveDB:
    return ArchiveDB()


@pytest.fixture
def builder(s3, db) -> Archiver:
    cfg = Settings(library_bucket=LIBRARY_BUCKET)
    return Archiver(cfg, s3, lambda: db, lambda: PARIS)


def stock(s3: FakeS3, db: ArchiveDB, photos: list[content.Photo], status: str = "ready") -> None:
    """Photos in the album, with their files in the library."""
    for p in photos:
        for key in (p.s3_key, p.thumb_key, p.web_key):
            if key:
                s3.objects[key] = f"bytes of {key}".encode()
    db.photos.setdefault(ALBUM, []).extend((p, status) for p in photos)


def unzip(s3: FakeS3, key: str) -> dict[str, bytes]:
    archive = zipfile.ZipFile(io.BytesIO(s3.objects[key]))
    return {name: archive.read(name) for name in archive.namelist()}


def test_a_requested_archive_is_built_in_capture_order_and_marked_ready(builder, s3, db):
    late, early = photo("a" * 64, "jpeg", "B.JPG", hour=12), photo("b" * 64, "jpeg", "A.JPG", hour=9)
    stock(s3, db, [late, early])
    db.add("x1", "jpeg")
    assert builder.build_next() is True
    row = db.archives["x1"]
    fp = content.fingerprint(content.content("jpeg", [late, early]))
    assert row["status"] == "ready" and row["fingerprint"] == fp
    assert row["s3_key"] == archive_key(USER, ALBUM, fp) == f"library/{USER}/archives/{ALBUM}/{fp}.zip"
    assert row["size_bytes"] == len(s3.objects[row["s3_key"]]) and row["file_count"] == row["done_files"] == 2
    archive = zipfile.ZipFile(io.BytesIO(s3.objects[row["s3_key"]]))
    assert archive.namelist() == ["A.JPG", "B.JPG"]
    assert archive.read("A.JPG") == s3.objects[early.s3_key]  # the original, byte for byte
    assert builder.build_next() is False  # nothing else waiting


def test_the_guest_archive_holds_jpeg_originals_and_web_sizes_never_a_raw(builder, s3, db):
    stock(s3, db, VECTOR[:3])
    db.add("g", "guest")
    builder.build_next()
    files = unzip(s3, db.archives["g"]["s3_key"])
    assert sorted(files) == ["DSC1.JPG", "DSC2.jpg"]
    assert files["DSC2.jpg"] == s3.objects[VECTOR[2].web_key]
    assert all(not name.endswith(".ARW") for name in files)


def test_nothing_is_built_while_a_photo_of_the_album_is_processing_or_before_its_time(builder, s3, db):
    stock(s3, db, [photo("a" * 64, "jpeg", "A.JPG")], status="processing")
    db.add("x1", "jpeg")
    db.add("x2", "raw", album_id="other", due=False)
    assert builder.build_next() is False
    db.photos[ALBUM] = [(p, "ready") for p, _ in db.photos[ALBUM]]
    assert builder.build_next() is True and db.archives["x1"]["status"] == "ready"
    assert db.archives["x2"]["status"] == "pending"


def test_same_content_reuses_the_file_of_another_archive(builder, s3, db):
    jpegs = [photo("a" * 64, "jpeg", "A.JPG"), photo("b" * 64, "jpeg", "B.JPG")]
    stock(s3, db, jpegs)
    db.add("j", "jpeg")
    builder.build_next()
    db.add("g", "guest")  # an album without RAW: the guests' archive is the JPEG one
    uploads = len(s3.objects)
    builder.build_next()
    assert db.archives["g"]["s3_key"] == db.archives["j"]["s3_key"] and db.archives["g"]["status"] == "ready"
    assert len(s3.objects) == uploads


def test_a_file_the_api_is_deleting_is_not_reused(builder, s3, db):
    """Its expiry deletes the file, then the row: the builder waits for the end, and builds its own."""
    stock(s3, db, [photo("a" * 64, "jpeg", "A.JPG")])
    db.add("j", "jpeg")
    builder.build_next()
    key = db.archives["j"]["s3_key"]
    db.expiring.add("j")
    del s3.objects[key]
    db.add("g", "guest")
    builder.build_next()
    assert set(db.archives) == {"g"} and db.archives["g"]["status"] == "ready"
    assert db.archives["g"]["s3_key"] == key in s3.objects


def test_a_rebuild_deletes_the_previous_file_unless_another_archive_uses_it(builder, s3, db):
    stock(s3, db, [photo("a" * 64, "jpeg", "A.JPG")])
    db.add("j", "jpeg")
    builder.build_next()
    db.add("g", "guest")
    builder.build_next()
    shared = db.archives["j"]["s3_key"]
    stock(s3, db, [photo("b" * 64, "jpeg", "B.JPG")])  # the album changed: both are asked for again
    db.archives["j"]["status"] = "pending"
    builder.build_next()
    assert shared in s3.objects  # the guests' archive still points at it
    db.archives["g"]["status"] = "pending"
    builder.build_next()
    assert shared not in s3.objects
    assert db.archives["g"]["s3_key"] == db.archives["j"]["s3_key"] in s3.objects


def test_an_archive_of_a_deleted_album_is_thrown_away(builder, s3, db):
    stock(s3, db, [photo("a" * 64, "jpeg", "A.JPG")])
    db.add("x1", "jpeg")
    db.vanish_on_ready.add("x1")
    builder.build_next()
    assert "x1" not in db.archives and s3.keys(f"library/{USER}/archives/") == []


def test_a_failed_build_is_marked_failed_and_leaves_no_file(builder, s3, db, caplog):
    missing = photo("a" * 64, "jpeg", "A.JPG")
    db.photos[ALBUM] = [(missing, "ready")]  # its original is not in the library
    db.add("x1", "jpeg")
    builder.build_next()
    assert db.archives["x1"]["status"] == "failed"
    assert s3.keys(f"library/{USER}/archives/") == [] and s3.uploads == {} and len(s3.aborted) == 1
    assert "could not build archive" in caplog.text


def test_an_empty_request_fails(builder, db):
    db.add("x1", "raw")
    builder.build_next()
    assert db.archives["x1"]["status"] == "failed"


def test_a_shutdown_mid_build_puts_the_request_back(builder, s3, db):
    stock(s3, db, [photo("a" * 64, "jpeg", "A.JPG"), photo("b" * 64, "jpeg", "B.JPG")])
    db.add("x1", "jpeg")
    builder.running = False
    builder.build_next()
    assert db.archives["x1"]["status"] == "pending" and s3.uploads == {} and s3.aborted


def test_progress_is_reported_while_building(builder, s3, db, monkeypatch):
    monkeypatch.setattr(archiver_module, "PROGRESS_EVERY_SECONDS", 0)
    stock(s3, db, [photo(c * 64, "jpeg", f"{c}.JPG") for c in "abc"])
    row = db.add("x1", "jpeg")
    seen = []
    execute = db.execute

    def spy(sql, params):
        if "SET done_files" in sql:
            seen.append((params[0], row["file_count"]))
        return execute(sql, params)

    monkeypatch.setattr(db, "execute", spy)
    builder.build_next()
    assert seen == [(1, 3), (2, 3), (3, 3)]


def test_builds_cut_short_by_a_crash_start_again(builder, db):
    db.add("x1", "jpeg", status="building")
    builder.recover()
    assert db.archives["x1"]["status"] == "pending"


def test_unused_archives_are_deleted_after_the_retention_with_their_file(builder, s3, db):
    stock(s3, db, [photo("a" * 64, "jpeg", "A.JPG")])
    db.add("old", "jpeg")
    builder.build_next()
    key = db.archives["old"]["s3_key"]
    db.archives["old"]["age_days"] = 31
    db.add("fresh", "raw", status="ready", s3_key=f"library/{USER}/archives/{ALBUM}/f.zip", age_days=29)
    db.add("waiting", "guest", age_days=400)  # pending: never expired
    assert builder.expire() == 1
    assert set(db.archives) == {"fresh", "waiting"} and key not in s3.objects


def test_expiry_keeps_a_file_another_archive_still_uses(builder, s3, db):
    key = f"library/{USER}/archives/{ALBUM}/same.zip"
    s3.objects[key] = b"zip"
    db.add("j", "jpeg", status="ready", s3_key=key, age_days=40)
    db.add("g", "guest", status="ready", s3_key=key, age_days=1)
    builder.expire()
    assert key in s3.objects and set(db.archives) == {"g"}


def test_expiry_runs_at_most_every_ten_minutes_and_never_when_retention_is_zero(builder, db):
    db.add("old", "jpeg", status="failed", age_days=99)
    assert builder.expire() == 1
    db.add("old2", "jpeg", status="failed", age_days=99)
    assert builder.expire() == 0  # too soon
    assert builder.expire(force=True) == 1
    builder.cfg.archive_retention_days = 0
    db.add("old3", "jpeg", status="failed", age_days=9999)
    assert builder.expire(force=True) == 0 and "old3" in db.archives


def test_run_builds_until_stopped_and_reconnects_after_losing_the_database(builder, s3, db, monkeypatch):
    stock(s3, db, [photo("a" * 64, "jpeg", "A.JPG")])
    db.add("x1", "jpeg")
    connects = []
    builder.connect = lambda: connects.append(1) or db
    passes = iter(range(100))

    def nap(_seconds):
        n = next(passes)
        if n == 0:
            db.lost = True  # the next pass fails on the database
        elif n == 1:
            db.lost = False
        else:
            builder.running = False

    monkeypatch.setattr(builder, "_sleep", nap)
    thread = threading.Thread(target=builder.run)
    thread.start()
    thread.join(timeout=10)
    assert not thread.is_alive()
    assert db.archives["x1"]["status"] == "ready"
    assert len(connects) >= 2  # dropped after the lost connection, opened again


def test_sleep_wakes_up_when_stopped(builder):
    builder.running = False
    builder._sleep(60)  # returns at once


# -- settings ---------------------------------------------------------------------------

REQUIRED = {
    "WORKER_S3_ACCESS_KEY_ID": "id",
    "WORKER_S3_SECRET_ACCESS_KEY": "secret",
    "WORKER_SFTPGO_PASSWORD": "pw",
}


@pytest.mark.parametrize(
    ("value", "days"), [(None, 30), ("", 30), ("7", 7), ("0", 0), ("-3", 30), ("week", 30)]
)
def test_retention_comes_from_the_environment(value, days):
    env = REQUIRED if value is None else {**REQUIRED, "WORKER_ARCHIVE_RETENTION_DAYS": value}
    assert Settings.from_env(env).archive_retention_days == days


def test_retention_is_reported_on_the_system_page():
    entries = {
        e["name"]: e for e in Settings.from_env({**REQUIRED, "WORKER_ARCHIVE_RETENTION_DAYS": "7"}).reported()
    }
    assert entries["WORKER_ARCHIVE_RETENTION_DAYS"]["value"] == "7"
    assert entries["WORKER_ARCHIVE_RETENTION_DAYS"]["group"] == "archives"
