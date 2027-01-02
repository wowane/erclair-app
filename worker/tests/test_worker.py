"""The worker loop with in-memory S3, SFTPGo and Postgres: ingest, quarantine, derive and replay."""

import io
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from PIL import Image
from support import LIBRARY_BUCKET, FakeDB, FakeS3, FakeSFTPGo, camera_jpeg, ingest_area

from erclair_worker import ingest
from erclair_worker.ingest import Worker
from erclair_worker.media.formats import parse_import_extensions
from erclair_worker.settings import Settings

SETTLED = (datetime.now(UTC) - timedelta(minutes=1)).replace(microsecond=0)


@pytest.fixture
def s3() -> FakeS3:
    return FakeS3()


@pytest.fixture
def sftpgo() -> FakeSFTPGo:
    return FakeSFTPGo()


@pytest.fixture
def db() -> FakeDB:
    return FakeDB(
        {
            "ana": ("u-ana", None, None, None),  # original, camera roll
            "ben": ("u-ben", 2048, 1024 * 1024, "album-ben"),  # web preset, live album
        }
    )


@pytest.fixture
def worker(s3, sftpgo, db) -> Worker:
    settings = Settings(database_url="", library_bucket=LIBRARY_BUCKET, settle_seconds=2)
    return Worker(settings, s3, ingest_area(sftpgo), db)


def upload(sftpgo: FakeSFTPGo, path: str, data: bytes, at: datetime = SETTLED) -> None:
    sftpgo.upload(path, data, at)


# -- ingest ------------------------------------------------------------------------


def test_each_user_gets_their_own_preset_and_album(worker, s3, db, sftpgo):
    photo = camera_jpeg()
    for user in ("ana", "ben"):
        upload(sftpgo, f"ingest/{user}/DCIM/100MSDCF/DSC00001.JPG", photo)
    assert worker.scan() == 2

    ana, ben = db.photos
    assert ana[0] == "u-ana" and ana[7] is None
    assert ana[1] == "DSC00001.JPG" and ana[2] == "/DCIM/100MSDCF/DSC00001.JPG"
    assert ana[8] == SETTLED  # received_at = when the camera finished the upload
    assert s3.objects[ana[3]] == photo and ana[5] == len(photo)  # original, byte for byte

    assert ben[0] == "u-ben" and ben[7] == "album-ben"
    stored = s3.objects[ben[3]]
    assert ben[5] == len(stored) <= 1024 * 1024
    assert max(Image.open(io.BytesIO(stored)).size) <= 2048

    for photo_id in ("p1", "p2"):
        status, thumb, web, blur, *_, width, height, _ = db.derived[photo_id]
        assert status == "ready" and thumb in s3.objects and web in s3.objects and blur
        assert (width, height) in ((2000, 3000), (1365, 2048))  # portrait: orientation 6 applied
        assert not Image.open(io.BytesIO(s3.objects[web])).getexif()  # no metadata, no GPS
    assert sftpgo.keys("ingest/") == [] and sftpgo.keys("processing/") == []


PARTIAL = ".sftpgo-upload.dcpodl5m4hpc73b6ec20.DSC1.JPG"  # SFTPGo's name for a file being sent


def test_a_stalled_transfer_is_left_alone_until_it_ends(worker, s3, db, sftpgo):
    photo = camera_jpeg(800, 600)
    upload(sftpgo, f"ingest/ana/DCIM/{PARTIAL}", photo[: len(photo) // 2])  # not written to for a minute
    assert worker.scan() == 0
    assert sftpgo.keys("") == [f"ingest/ana/DCIM/{PARTIAL}"]
    assert db.photos == [] and db.events == [] and s3.objects == {}

    del sftpgo.files[f"ingest/ana/DCIM/{PARTIAL}"]  # the transfer ends: SFTPGo renames the file
    upload(sftpgo, "ingest/ana/DCIM/DSC1.JPG", photo)
    assert worker.scan() == 1
    assert [p[1] for p in db.photos] == ["DSC1.JPG"] and db.status["p1"] == "ready"


@pytest.mark.parametrize(
    ("path", "at", "folder"),
    [
        (f"ingest/ana/DCIM/{PARTIAL}", SETTLED - timedelta(days=2), "/DCIM/"),  # SFTPGo crashed meanwhile
        (f"processing/ana/1700000000~{PARTIAL}", SETTLED, "/"),  # claimed by an older worker
    ],
)
def test_an_abandoned_partial_file_is_quarantined_not_imported(worker, s3, db, sftpgo, path, at, folder):
    upload(sftpgo, path, camera_jpeg(800, 600)[:5000], at)
    assert worker.scan() == 1
    assert sftpgo.keys("") == [f"quarantine/incomplete/ana{folder}{PARTIAL}"]
    assert db.photos == [] and s3.objects == {}
    [event] = db.events  # the photographer sees the name the camera gave
    assert (event["outcome"], event["reason"]) == ("rejected", "incomplete")
    assert (event["file_name"], event["ftp_path"]) == ("DSC1.JPG", f"{folder}DSC1.JPG")


def test_originals_are_written_to_the_library_bucket_with_their_type(worker, s3, db, sftpgo):
    upload(sftpgo, "ingest/ana/DSC1.JPG", camera_jpeg(800, 600))
    upload(sftpgo, "ingest/ana/DSC2.ARW", b"II*\x00" + b"\x00" * 4000)
    worker.scan()  # FakeS3 fails the test on anything but the library bucket
    jpeg, raw = db.photos
    assert s3.content_types[jpeg[3]] == "image/jpeg"
    assert s3.content_types[raw[3]] == "application/octet-stream"


def test_library_layout_is_content_addressed(worker, s3, db, sftpgo):
    upload(sftpgo, "ingest/ana/DSC1.JPG", camera_jpeg(800, 600))
    worker.scan()
    sha = db.photos[0][6]
    assert db.photos[0][3] == f"library/u-ana/originals/{sha[:2]}/{sha}.jpg"
    assert db.derived["p1"][1] == f"library/u-ana/thumbs/{sha[:2]}/{sha}.jpg"


def test_duplicate_is_stored_once_and_not_derived_twice(worker, s3, db, sftpgo):
    photo = camera_jpeg(800, 600)
    upload(sftpgo, "ingest/ana/DSC1.JPG", photo)
    upload(sftpgo, "ingest/ana/DSC1-copy.JPG", photo)
    worker.scan()
    assert len(db.photos) == 1 and list(db.derived) == ["p1"]
    assert (
        sftpgo.keys("ingest/") == [] and sftpgo.keys("processing/") == []
    )  # the duplicate upload is consumed too


def test_same_file_from_two_photographers_is_two_photos(worker, s3, db, sftpgo):
    photo = camera_jpeg(800, 600)
    upload(sftpgo, "ingest/ana/DSC1.JPG", photo)
    upload(sftpgo, "ingest/ben/DSC1.JPG", photo)
    worker.scan()
    assert [p[0] for p in db.photos] == ["u-ana", "u-ben"]


def test_raw_is_stored_as_uploaded_even_without_preview(worker, s3, db, sftpgo):
    raw = b"II*\x00" + b"\x00" * 4000  # valid magic, no preview inside
    upload(sftpgo, "ingest/ben/DSC00002.ARW", raw)
    worker.scan()
    (row,) = db.photos
    assert row[3].endswith(".arw") and row[4] == "raw"
    assert s3.objects[row[3]] == raw and row[7] == "album-ben"  # never resized, even with a preset
    status, thumb, *_ = db.derived["p1"]
    assert status == "failed" and thumb is None  # stored anyway, shown as "no preview"


# -- quarantine --------------------------------------------------------------------


@pytest.mark.parametrize(
    "key, data, reason",
    [
        ("ingest/ana/DCIM/fake.JPG", b"GIF89a" + b"\x00" * 100, "invalid"),  # wrong content
        ("ingest/ana/DCIM/swap.ARW", None, "invalid"),  # JPEG bytes with a RAW extension
        ("ingest/ana/notes.txt", b"hello", "invalid"),  # not a photo
        ("ingest/ana/IMG_0001.HEIC", b"\x00\x00\x00\x18ftypheic" + b"\x00" * 20, "invalid"),  # unsupported
        ("ingest/ghost/DSC1.JPG", None, "unknown-user"),  # FTP account without app user
    ],
)
def test_bad_files_are_quarantined_never_deleted(worker, s3, db, key, data, reason, sftpgo):
    data = data if data is not None else camera_jpeg(64, 48)
    upload(sftpgo, key, data)
    worker.scan()
    assert db.photos == []
    dest = f"quarantine/{reason}/{key.removeprefix('ingest/')}"
    assert sftpgo.files == {dest: data} and s3.objects == {}


# -- import extensions -------------------------------------------------------------


def test_excluded_formats_are_logged_and_dropped_without_download(worker, s3, db, monkeypatch, sftpgo):
    worker.cfg.import_extensions = parse_import_extensions("jpg,jpeg")  # JPEG only
    photo = camera_jpeg(800, 600)
    upload(sftpgo, "ingest/ana/DCIM/DSC00001.JPG", photo)
    upload(sftpgo, "ingest/ana/DCIM/DSC00001.ARW", b"II*\x00" + b"\x00" * 4000)
    upload(sftpgo, "ingest/ana/DCIM/IMG_0001.HEIC", b"\x00\x00\x00\x18ftypheic" + b"\x00" * 20)
    digested = []
    digest = worker.digest
    monkeypatch.setattr(worker, "digest", lambda up: digested.append(up.filename) or digest(up))
    assert worker.scan() == 3

    assert [p[1] for p in db.photos] == ["DSC00001.JPG"]
    assert "DSC00001.ARW" not in digested  # decided on the name alone
    events = {e["file_name"]: e for e in db.events}
    assert (events["DSC00001.ARW"]["outcome"], events["DSC00001.ARW"]["reason"]) == ("rejected", "excluded")
    assert events["IMG_0001.HEIC"]["reason"] == "unsupported"  # unknown formats are still quarantined
    assert sftpgo.keys("ingest/") == [] and sftpgo.keys("quarantine/") == [
        "quarantine/invalid/ana/DCIM/IMG_0001.HEIC"
    ]


def test_excluded_extension_is_checked_before_content(worker, s3, db, sftpgo):
    worker.cfg.import_extensions = parse_import_extensions("raw")  # RAW only
    upload(sftpgo, "ingest/ana/DSC1.JPG", b"GIF89a" + b"\x00" * 100)  # would be a mismatch if imported
    worker.scan()
    assert db.photos == [] and db.events[0]["reason"] == "excluded" and sftpgo.files == {}


# -- import log --------------------------------------------------------------------


def test_every_upload_is_logged_with_its_outcome(worker, s3, db, sftpgo):
    photo = camera_jpeg()
    upload(sftpgo, "ingest/ben/DCIM/A.JPG", photo)  # web preset: fitted
    upload(sftpgo, "ingest/ben/DCIM/B.JPG", photo)  # same bytes: duplicate of A
    upload(sftpgo, "ingest/ben/DCIM/C.HEIC", b"\x00\x00\x00\x18ftypheic" + b"\x00" * 20)
    upload(sftpgo, "ingest/ben/DCIM/D.ARW", camera_jpeg(64, 48))  # JPEG bytes behind a RAW name
    upload(sftpgo, "ingest/ghost/E.JPG", photo)  # no app user: nobody's log
    worker.scan()

    events = {e["file_name"]: e for e in db.events}
    assert set(events) == {"A.JPG", "B.JPG", "C.HEIC", "D.ARW"}
    a, b = events["A.JPG"], events["B.JPG"]
    assert (a["outcome"], a["photo_id"], a["user_id"]) == ("stored", "p1", "u-ben")
    assert a["ftp_path"] == "/DCIM/A.JPG" and a["received_at"] == SETTLED
    assert a["size_bytes"] == len(photo) > a["stored_bytes"] == db.photos[0][5]  # fitted size kept
    assert (b["outcome"], b["photo_id"], b["stored_bytes"]) == ("duplicate", "p1", None)
    assert (events["C.HEIC"]["outcome"], events["C.HEIC"]["reason"]) == ("rejected", "unsupported")
    assert (events["D.ARW"]["outcome"], events["D.ARW"]["reason"]) == ("rejected", "mismatch")


def test_replayed_upload_is_logged_once(worker, s3, db, sftpgo):
    photo = camera_jpeg(800, 600)
    upload(sftpgo, "ingest/ana/DSC1.JPG", photo)
    worker.scan()
    upload(sftpgo, "ingest/ana/DSC1.JPG", photo)  # listed again after a crash: same upload
    worker.scan()
    assert [e["outcome"] for e in db.events] == ["stored"]


# -- scan --------------------------------------------------------------------------


def test_scan_waits_for_uploads_to_settle_and_walks_folders(worker, sftpgo, db):
    upload(sftpgo, "ingest/ana/DCIM/", b"")  # an empty folder the camera made
    fresh = datetime.now(UTC).replace(microsecond=0)  # still being renamed by the camera
    upload(sftpgo, "ingest/ana/DSC1.JPG", camera_jpeg(64, 48), at=fresh)
    assert worker.scan() == 0
    assert list(sftpgo.files) == ["ingest/ana/DSC1.JPG"]  # not even claimed
    assert worker.settles_at == fresh + timedelta(seconds=2)  # the next pass comes then, not a poll later


def test_a_file_is_claimed_before_it_is_read(worker, sftpgo, db):
    upload(sftpgo, "ingest/ana/DCIM/DSC1.JPG", camera_jpeg(64, 48))
    worker.scan()
    claim = f"processing/ana/{int(SETTLED.timestamp())}~DCIM%2FDSC1.JPG"
    steps = [c for c in sftpgo.calls if c[1] != "dirs"]
    assert steps == [
        (
            "POST",
            "file-actions/move",
            "ingest/ana/DCIM/DSC1.JPG",
        ),  # the folder was missing: made, moved again
        ("POST", "file-actions/move", "ingest/ana/DCIM/DSC1.JPG"),
        ("GET", "files", claim),
        ("DELETE", "files", claim),
    ]
    assert db.photos[0][2] == "/DCIM/DSC1.JPG" and sftpgo.files == {}


def test_the_same_name_sent_again_during_ingest_is_not_lost(worker, sftpgo, db, monkeypatch):
    first, second = camera_jpeg(64, 48), camera_jpeg(80, 60)
    upload(sftpgo, "ingest/ana/DSC1.JPG", first)
    real = worker.digest

    def digest_while_the_camera_resends(up):
        upload(sftpgo, "ingest/ana/DSC1.JPG", second)
        monkeypatch.setattr(worker, "digest", real)
        return real(up)

    monkeypatch.setattr(worker, "digest", digest_while_the_camera_resends)
    worker.scan()
    assert sftpgo.files == {"ingest/ana/DSC1.JPG": second}  # the worker deleted what it had read only
    worker.scan()
    assert len(db.photos) == 2 and sftpgo.files == {}


def test_a_claim_left_by_a_crash_is_resumed(worker, sftpgo, db):
    at = SETTLED - timedelta(hours=1)
    upload(sftpgo, f"processing/ana/{int(at.timestamp())}~DCIM%2F100%25%2FDSC1.JPG", camera_jpeg(64, 48))
    upload(sftpgo, "processing/ana/stray.txt", b"not written by the worker")
    assert worker.scan() == 1
    assert db.photos[0][2] == "/DCIM/100%/DSC1.JPG" and db.photos[0][8] == at  # path and upload time kept
    assert list(sftpgo.files) == ["processing/ana/stray.txt"]  # left alone


def test_a_file_gone_before_its_claim_is_skipped(worker, sftpgo, db, monkeypatch, caplog):
    upload(sftpgo, "ingest/ana/DSC1.JPG", camera_jpeg(64, 48))
    monkeypatch.setattr(worker.area, "claim", lambda f: None)  # being overwritten: SFTPGo answers 404
    assert worker.scan() == 0 and db.photos == [] and "failed" not in caplog.text


def test_a_download_of_the_wrong_size_is_retried(worker, sftpgo, db, monkeypatch, caplog):
    upload(sftpgo, "ingest/ana/DSC1.JPG", camera_jpeg(64, 48))
    real = worker.area.read
    monkeypatch.setattr(worker.area, "read", lambda f: iter([b"short"]))
    assert worker.scan() == 0 and db.photos == []
    assert "got 5 bytes" in caplog.text and sftpgo.keys("processing/ana/")
    monkeypatch.setattr(worker.area, "read", real)
    assert worker.scan() == 1 and len(db.photos) == 1 and sftpgo.files == {}


def test_one_failing_file_does_not_block_the_others(worker, sftpgo, db, monkeypatch, caplog):
    upload(sftpgo, "ingest/ana/A.JPG", camera_jpeg(64, 48))
    upload(sftpgo, "ingest/ana/B.JPG", camera_jpeg(64, 48))
    real = worker.consume

    def flaky(up):
        if up.filename == "A.JPG":
            raise ConnectionError("S3 hiccup")
        return real(up)

    monkeypatch.setattr(worker, "consume", flaky)
    assert worker.scan() == 1
    (left,) = sftpgo.keys("processing/")  # kept, retried next pass
    assert left.endswith("~A.JPG")
    assert worker.settles_at is None  # a failure waits for the next poll: no busy loop on a broken file
    assert "failed to consume /processing/ana/" in caplog.text


def test_scan_stops_when_asked(worker, sftpgo, db):
    upload(sftpgo, "ingest/ana/A.JPG", camera_jpeg(64, 48))
    worker.running = False
    assert worker.scan() == 0 and db.photos == []


# -- failure handling --------------------------------------------------------------


def test_jpeg_that_cannot_be_fitted_is_kept_as_uploaded(worker, s3, db, monkeypatch, sftpgo):
    def broken_fit(data, limits):
        raise OSError("truncated")

    monkeypatch.setattr(ingest, "fit_jpeg", broken_fit)
    photo = camera_jpeg()
    upload(sftpgo, "ingest/ben/DSC1.JPG", photo)  # ben has the web preset
    worker.scan()
    assert s3.objects[db.photos[0][3]] == photo  # never lose a photo


def test_derive_crash_marks_the_photo_failed(worker, s3, db, monkeypatch, sftpgo):
    def broken_derive(*args):
        raise MemoryError("decompression bomb")

    monkeypatch.setattr(ingest, "derive", broken_derive)
    upload(sftpgo, "ingest/ana/DSC1.JPG", camera_jpeg(64, 48))
    worker.scan()
    assert db.status == {"p1": "failed"} and db.derived == {}
    assert s3.keys("library/u-ana/originals/")  # the original is safe


# -- backfill ----------------------------------------------------------------------


def test_backfill_derives_photos_left_processing(worker, s3, db):
    """Crash between insert and derive: the next pass finishes the job from the stored original."""
    photo = camera_jpeg(800, 600)
    s3.objects["library/u-ana/originals/ab/abc.jpg"] = photo
    db.backlog = [("p7", "u-ana", "library/u-ana/originals/ab/abc.jpg", "abc", "jpeg", "DSC7.JPG")]
    db.status["p7"] = "processing"
    assert worker.backfill() == 1
    assert db.status["p7"] == "ready"
    assert db.derived["p7"][1] == "library/u-ana/thumbs/ab/abc.jpg"


def test_photo_deleted_while_derived_leaves_no_derivatives(worker, s3, db):
    """The photographer deletes a photo the worker is deriving: the new thumbnail is not orphaned."""
    s3.objects["library/u-ana/originals/ab/abc.jpg"] = camera_jpeg(2400, 1600)
    db.backlog = [("p7", "u-ana", "library/u-ana/originals/ab/abc.jpg", "abc", "jpeg", "DSC7.JPG")]
    db.deleted.add("p7")
    worker.backfill()
    assert "p7" not in db.derived
    assert s3.keys("library/u-ana/thumbs/") == [] and s3.keys("library/u-ana/web/") == []


def test_backfill_marks_photos_with_a_missing_original_failed(worker, s3, db):
    db.backlog = [("p8", "u-ana", "library/u-ana/originals/zz/gone.jpg", "gone", "jpeg", "DSC8.JPG")]
    assert worker.backfill() == 1
    assert db.status["p8"] == "failed"


def test_replaying_a_crashed_ingest_is_harmless(worker, s3, db, sftpgo):
    """Crash after the copy but before deleting the uploaded file: the replay finds the row already there."""
    photo = camera_jpeg(800, 600)
    upload(sftpgo, "ingest/ana/DSC1.JPG", photo)
    worker.scan()
    upload(sftpgo, "ingest/ana/DSC1.JPG", photo)  # same file listed again after a crash
    worker.scan()
    assert len(db.photos) == 1 and s3.keys("ingest/") == []
    assert len(s3.keys("library/u-ana/originals/")) == 1


def test_an_original_deleted_while_it_was_stored_is_stored_again(worker, s3, db, sftpgo, monkeypatch):
    """The camera sends again a photo that expired: the API deletes the objects between our copy and our insert."""
    photo = camera_jpeg(800, 600)
    record = worker._record

    def deleted_first(owner, up, dest, *args):
        del s3.objects[dest]
        return record(owner, up, dest, *args)

    monkeypatch.setattr(worker, "_record", deleted_first)
    upload(sftpgo, "ingest/ana/DSC1.JPG", photo)
    assert worker.scan() == 1
    assert s3.objects[db.photos[0][3]] == photo
    assert s3.content_types[db.photos[0][3]] == "image/jpeg"
    assert db.status["p1"] == "ready" and sftpgo.keys("processing/") == []


def test_a_photo_deleted_as_soon_as_it_is_stored_leaves_no_file(worker, s3, db, sftpgo, monkeypatch):
    """The photographer deletes it between our insert and the check that its original is there."""
    record = worker._record

    def deleted_right_after(owner, up, dest, *args):
        photo_id = record(owner, up, dest, *args)
        db.deleted.add(photo_id)
        del s3.objects[dest]
        return photo_id

    monkeypatch.setattr(worker, "_record", deleted_right_after)
    upload(sftpgo, "ingest/ana/DSC1.JPG", camera_jpeg(800, 600))
    assert worker.scan() == 1
    assert s3.objects == {} and sftpgo.keys("processing/") == []


def test_a_duplicate_of_a_photo_deleted_meanwhile_is_not_lost(worker, s3, db, sftpgo, monkeypatch, caplog):
    """The API deletes the photo between our insert, which found it, and the look-up of what it duplicates."""
    photo = camera_jpeg(800, 600)
    upload(sftpgo, "ingest/ana/DSC1.JPG", photo)
    worker.scan()
    execute = db.execute

    def deleted_before_the_lookup(sql, params):
        if sql.startswith("SELECT id FROM photos WHERE user_id"):
            assert "FOR KEY SHARE" in sql  # else a deletion not committed yet goes unseen
            s3.objects.clear()
            db.photos.clear()
            monkeypatch.setattr(db, "execute", execute)
        return execute(sql, params)

    monkeypatch.setattr(db, "execute", deleted_before_the_lookup)
    upload(sftpgo, "ingest/ana/DSC1-again.JPG", photo)
    assert worker.scan() == 0 and "will retry" in caplog.text
    assert len(sftpgo.keys("processing/")) == 1  # still claimed
    assert [e["outcome"] for e in db.events] == ["stored"]  # not logged as a duplicate

    assert worker.scan() == 1
    assert s3.objects[db.photos[0][3]] == photo and sftpgo.keys("processing/") == []
    assert [e["outcome"] for e in db.events] == ["stored", "stored"]


# -- main loop ---------------------------------------------------------------------


def test_run_survives_errors_and_reconnects_on_lost_database(worker, monkeypatch):
    import psycopg

    calls = []

    def scan():
        calls.append("scan")
        if len(calls) == 1:
            raise psycopg.OperationalError("server closed the connection")
        if len(calls) == 2:
            raise RuntimeError("anything else")
        worker.running = False
        return 0

    reconnects = []
    monkeypatch.setattr(worker, "scan", scan)
    monkeypatch.setattr(worker, "backfill", lambda: 0)
    monkeypatch.setattr(worker, "reconnect", lambda: reconnects.append(1))
    monkeypatch.setattr(ingest.time, "sleep", lambda s: None)
    worker.run()
    assert calls == ["scan"] * 3 and reconnects == [1]


NOW = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("settles_at", "worked", "wait"),
    [
        (None, False, 3.0),  # nothing going on: the poll interval
        (None, True, 0.0),  # files were stored: look again right away
        (NOW + timedelta(seconds=1.5), False, 1.5),  # an upload settles before the next poll
        (NOW + timedelta(seconds=10), False, 3.0),  # ...or after it: the poll comes first
        (NOW - timedelta(seconds=1), False, 0.0),  # already settled
    ],
)
def test_next_pass_comes_as_soon_as_there_is_something_to_take(settles_at, worked, wait):
    assert ingest.next_pass_in(3, settles_at, NOW, worked) == wait


def test_run_looks_again_right_away_after_storing_files(worker, monkeypatch):
    passes = iter([2, 0])
    sleeps = []

    def sleep(seconds):
        sleeps.append(seconds)
        worker.running = len(sleeps) < 2

    monkeypatch.setattr(worker, "scan", lambda: next(passes))
    monkeypatch.setattr(worker, "backfill", lambda: 0)
    monkeypatch.setattr(worker, "heartbeat", lambda: None)
    monkeypatch.setattr(ingest.time, "sleep", sleep)
    worker.run()
    assert sleeps == [0.0, worker.cfg.poll_seconds]


# -- system page -------------------------------------------------------------------


def test_heartbeat_reports_version_and_config_without_secrets(worker, s3, db, monkeypatch):
    monkeypatch.setenv("APP_VERSION", "main-70a31bb")
    monkeypatch.setenv("WORKER_S3_SECRET_ACCESS_KEY", "s3-secret-value")
    worker.cfg.s3_secret_access_key = "s3-secret-value"
    worker.cfg.instance_id = "worker-1"
    worker.heartbeat()
    version, config, started_at = db.instances["worker-1"]
    assert version == "main-70a31bb" and started_at == worker.started_at
    entries = {e["name"]: e for e in config}
    assert entries["WORKER_SETTLE_SECONDS"]["value"] == "2"
    assert entries["WORKER_IMPORT_EXTENSIONS"]["value"] == "jpeg,jpg,raw"
    assert entries["WORKER_SFTPGO_USER"]["value"] == "erclair-service"
    assert entries["WORKER_SFTPGO_PASSWORD"]["value"] is None
    assert entries["WORKER_S3_LIBRARY_BUCKET"]["value"] == LIBRARY_BUCKET
    assert entries["WORKER_S3_SECRET_ACCESS_KEY"] == {
        "group": "storage",
        "name": "WORKER_S3_SECRET_ACCESS_KEY",
        "value": None,
        "secret": True,
        "set": True,
        "default": False,
    }
    assert "s3-secret-value" not in repr(config)

    worker.heartbeat()  # throttled: at most one upsert every 15 s
    assert db.beats == 1
    worker.beat_at -= ingest.HEARTBEAT_SECONDS
    worker.heartbeat()
    assert db.beats == 2

    worker.unregister()  # clean shutdown: the system page stops listing it
    assert db.instances == {}


def test_heartbeat_never_blocks_ingest(worker, monkeypatch):
    import psycopg

    def broken(sql, params):
        raise psycopg.errors.UndefinedTable("worker_instances")

    monkeypatch.setattr(worker.db, "execute", broken)
    worker.heartbeat()  # logged, not raised

    def lost(sql, params):
        raise psycopg.OperationalError("server closed the connection")

    monkeypatch.setattr(worker.db, "execute", lost)
    worker.beat_at = None
    with pytest.raises(psycopg.OperationalError):  # the loop reconnects
        worker.heartbeat()


# -- camera time zone: environment, then the admin's choice, then Paris -------------


def test_camera_tz_comes_from_the_environment_first(s3, db):
    db.saved_timezone = ("America/Montreal",)
    settings = Settings(database_url="", library_bucket=LIBRARY_BUCKET, camera_tz=ZoneInfo("Asia/Tokyo"))
    w = Worker(settings, s3, ingest_area(FakeSFTPGo()), db)
    assert w.camera_tz().key == "Asia/Tokyo"


def test_camera_tz_defaults_to_paris_then_follows_the_admin(worker, db, monkeypatch):
    assert worker.camera_tz().key == "Europe/Paris"

    db.saved_timezone = ("America/Montreal",)
    assert worker.camera_tz().key == "Europe/Paris"  # read at most every 30 s
    worker._saved_tz = (worker._saved_tz[0] - ingest.SETTINGS_TTL_SECONDS, None)
    assert worker.camera_tz().key == "America/Montreal"


def test_camera_tz_ignores_a_zone_it_does_not_know(worker, db):
    db.saved_timezone = ("Mars/Base",)
    assert worker.camera_tz().key == "Europe/Paris"


def test_heartbeat_reports_the_zone_in_use(worker, db):
    db.saved_timezone = ("America/Montreal",)
    worker.cfg.instance_id = "worker-1"
    worker.heartbeat()
    entries = {e["name"]: e for e in db.instances["worker-1"][1]}
    assert entries["WORKER_CAMERA_TIMEZONE"]["value"] == "America/Montreal"
    assert entries["WORKER_CAMERA_TIMEZONE"]["default"] is True  # not set in the environment


# -- settings ----------------------------------------------------------------------


def test_settings_are_read_from_the_environment_when_asked_for_not_at_import():
    env = {
        "WORKER_DATABASE_URL": "postgresql://u:p@db/erclair",
        "WORKER_SFTPGO_URL": "http://sftpgo:8080",
        "WORKER_SFTPGO_USER": "svc",
        "WORKER_SFTPGO_PASSWORD": "pw",
        "WORKER_S3_LIBRARY_BUCKET": "photos",
        "WORKER_S3_ACCESS_KEY_ID": "id",
        "WORKER_S3_SECRET_ACCESS_KEY": "secret",
        "WORKER_POLL_SECONDS": "7",
        "WORKER_IMPORT_EXTENSIONS": "jpg,jpeg",
        "WORKER_CAMERA_TIMEZONE": "Asia/Tokyo",
        "WORKER_METRICS_PORT": "9100",
    }
    cfg = Settings.from_env(env)
    assert (cfg.sftpgo_url, cfg.sftpgo_user, cfg.sftpgo_password) == ("http://sftpgo:8080", "svc", "pw")
    assert cfg.library_bucket == "photos"
    assert (cfg.poll_seconds, cfg.metrics_port) == (7, 9100)
    assert cfg.import_extensions == parse_import_extensions("jpg,jpeg")
    assert cfg.camera_tz is not None and cfg.camera_tz.key == "Asia/Tokyo"
    assert (cfg.s3_access_key_id, cfg.s3_endpoint) == ("id", "http://localhost:8333")


REQUIRED = {
    "WORKER_S3_ACCESS_KEY_ID": "id",
    "WORKER_S3_SECRET_ACCESS_KEY": "secret",
    "WORKER_SFTPGO_PASSWORD": "pw",
}


def test_settings_defaults():
    cfg = Settings.from_env(REQUIRED)
    assert (cfg.sftpgo_url, cfg.sftpgo_user) == ("http://localhost:8080", "erclair-service")
    assert cfg.library_bucket == "erclair-library"


@pytest.mark.parametrize("missing", list(REQUIRED))
def test_settings_need_the_credentials(missing):
    with pytest.raises(KeyError):
        Settings.from_env({k: v for k, v in REQUIRED.items() if k != missing})


def test_an_unknown_camera_zone_in_the_environment_falls_through():
    assert Settings.from_env({**REQUIRED, "WORKER_CAMERA_TIMEZONE": "Mars/Olympus"}).camera_tz is None
