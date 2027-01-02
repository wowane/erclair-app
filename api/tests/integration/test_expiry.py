"""Expiry of the library: what a scheduled job deletes, what it never touches, and who may ask for it."""

import time
import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from threading import Thread

import pytest
from botocore.exceptions import EndpointConnectionError
from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import OperationalError

from erclair_api.db import session_scope
from erclair_api.db.models import (
    Album,
    AlbumArchive,
    ArchiveKind,
    ArchiveStatus,
    ImportEvent,
    ImportOutcome,
    Photo,
)
from erclair_api.library import expiry

from .test_audit import events, only
from .test_photos import roll_ids, stored

URL = "/api/library/expired"
TOKEN = "t" * 64
HEADERS = {"Authorization": f"Bearer {TOKEN}"}
NOTHING = {"photos": 0, "albums": 0, "bytes": 0}
DONE = {"archives": 0, "refused": 0, "remaining": False}


def days_ago(days: float) -> datetime:
    return datetime.now(UTC) - timedelta(days=days)


@pytest.fixture
def configure(app, monkeypatch):
    def _configure(**values) -> None:
        monkeypatch.setitem(app.config, "CFG", replace(app.config["CFG"], **values))

    return _configure


@pytest.fixture
def job(app, configure):
    """The scheduled job, on an instance that keeps photos 7 days."""
    configure(library_expiry_days=7, library_expired_token=TOKEN)
    return app.test_client()


@pytest.fixture
def add_album(photographer):
    def _add(age: float, live: bool = False, name: str = "Gala") -> uuid.UUID:
        r = photographer.client.post("/api/me/albums", json={"name": name, "live": live})
        album_id = uuid.UUID(r.json["id"])
        with session_scope() as db:
            db.execute(update(Album).where(Album.id == album_id).values(created_at=days_ago(age)))
        return album_id

    return _add


def add_archive(
    user_id: uuid.UUID,
    album_id: uuid.UUID,
    storage,
    status: ArchiveStatus = ArchiveStatus.ready,
    kind: ArchiveKind = ArchiveKind.jpeg,
    hours: float = 0,
    downloaded: float | None = None,
    file: str | None = None,
) -> str:
    """Built, and downloaded if it was, that many hours ago. Two archives of an album may share one `file`."""
    key = f"library/{user_id}/archives/{album_id}/{file or kind.value}.zip"
    storage.objects[key] = 1
    with session_scope() as db:
        db.add(
            AlbumArchive(
                album_id=album_id,
                user_id=user_id,
                kind=kind,
                status=status,
                fingerprint="f",
                s3_key=key,
                built_at=days_ago(hours / 24),
                downloaded_at=None if downloaded is None else days_ago(downloaded / 24),
            )
        )
    return key


def album_ids() -> set[uuid.UUID]:
    with session_scope() as db:
        return set(db.scalars(select(Album.id)))


def count(model) -> int:
    with session_scope() as db:
        return db.scalar(select(func.count()).select_from(model))


# -- who may call --------------------------------------------------------------------


@pytest.mark.parametrize("method", ["get", "delete"])
def test_only_the_token_opens_the_route(job, admin, photographer, add_photo, method):
    photo = add_photo(photographer.id, created_at=days_ago(8))
    refused = [
        getattr(job, method)(URL),
        getattr(job, method)(URL, headers={"Authorization": "Bearer wrong"}),
        getattr(job, method)(URL, headers={"Authorization": "Bearer é"}),
        getattr(job, method)(URL, headers={"Authorization": f"Basic {TOKEN}"}),
        getattr(admin, method)(URL),  # not even the admin's session
        getattr(photographer.client, method)(URL),
    ]
    assert [(r.status_code, r.json["error"]) for r in refused] == [(401, "unauthenticated")] * 6
    assert roll_ids(photographer.client) == [str(photo.id)]


def test_the_token_opens_nothing_else(job):
    for path in ("/api/admin/users", "/api/me/albums", "/api/auth/me"):
        assert job.get(path, headers=HEADERS).status_code == 401


@pytest.mark.parametrize("method", ["get", "delete"])
def test_the_route_is_closed_without_a_token(app, configure, method):
    configure(library_expiry_days=7)
    for headers in ({}, {"Authorization": "Bearer "}, HEADERS):
        assert getattr(app.test_client(), method)(URL, headers=headers).status_code == 404


@pytest.mark.parametrize("days", [0, -7])
def test_photos_are_kept_forever_by_default(app, configure, photographer, add_photo, days):
    configure(library_expired_token=TOKEN, library_expiry_days=days)
    photo = add_photo(photographer.id, created_at=days_ago(5000))
    assert app.test_client().get(URL, headers=HEADERS).json == {"expiry_days": 0, **NOTHING}
    assert app.test_client().delete(URL, headers=HEADERS).json == {**NOTHING, **DONE}
    assert roll_ids(photographer.client) == [str(photo.id)]


# -- what goes -----------------------------------------------------------------------


def test_expired_photos_go_with_their_files(job, photographer, add_photo, storage):
    old = [add_photo(photographer.id, created_at=days_ago(age), size_bytes=10) for age in (7.01, 30)]
    recent = add_photo(photographer.id, created_at=days_ago(6.99))
    for photo in old:
        stored(storage, photo)
    kept = stored(storage, recent)

    due = {"photos": 2, "albums": 0, "bytes": 20}
    assert job.get(URL, headers=HEADERS).json == {"expiry_days": 7, **due}
    assert len(storage.objects) == 9  # counting deletes nothing
    assert job.delete(URL, headers=HEADERS).json == {**due, **DONE}
    assert sorted(storage.objects) == sorted(kept)
    assert roll_ids(photographer.client) == [str(recent.id)]
    assert job.delete(URL, headers=HEADERS).json == {**NOTHING, **DONE}


def test_the_clock_of_the_camera_does_not_count(job, photographer, add_photo):
    """Only the arrival counts: not the capture time, nor the date of the uploaded file."""
    wrong = days_ago(3000)
    just_in = add_photo(photographer.id, taken_at=wrong, received_at=wrong)
    add_photo(photographer.id, taken_at=days_ago(-3000), received_at=days_ago(0), created_at=days_ago(8))
    assert job.delete(URL, headers=HEADERS).json["photos"] == 1
    assert roll_ids(photographer.client) == [str(just_in.id)]


def test_albums_go_once_old_and_empty(job, photographer, add_photo, add_album):
    finished, mixed, unused, new = add_album(8), add_album(8), add_album(8), add_album(1)
    add_photo(photographer.id, album_id=finished, created_at=days_ago(8))
    add_photo(photographer.id, album_id=mixed, created_at=days_ago(8))
    recent = add_photo(photographer.id, album_id=mixed)

    assert job.get(URL, headers=HEADERS).json["albums"] == 2
    assert job.delete(URL, headers=HEADERS).json["albums"] == 2
    assert album_ids() == {mixed, new} and unused not in album_ids()
    left = photographer.client.get(f"/api/me/albums/{mixed}").json["photos"]
    assert [p["id"] for p in left] == [str(recent.id)]


def test_the_live_album_stays(job, photographer, add_photo, add_album):
    live = add_album(30, live=True)
    add_photo(photographer.id, album_id=live, created_at=days_ago(8))
    assert job.get(URL, headers=HEADERS).json["albums"] == 0
    assert job.delete(URL, headers=HEADERS).json == {**NOTHING, **DONE, "photos": 1, "bytes": 1001}
    assert photographer.client.get("/api/me/albums").json["live_album_id"] == str(live)


def test_archives_holding_expired_photos_go_too(job, photographer, add_photo, add_album, storage):
    finished, mixed, untouched = add_album(8), add_album(8), add_album(8)
    add_photo(photographer.id, album_id=finished, created_at=days_ago(8))
    add_photo(photographer.id, album_id=mixed, created_at=days_ago(8))
    for album_id in (mixed, untouched):
        add_photo(photographer.id, album_id=album_id)
    for album_id in (finished, mixed):
        add_archive(photographer.id, album_id, storage)
    kept = add_archive(photographer.id, untouched, storage)

    job.delete(URL, headers=HEADERS)
    assert list(storage.objects) == [kept]
    assert count(AlbumArchive) == 1


def test_archives_someone_waits_for_are_built_again(job, photographer, add_photo, add_album, storage):
    album_id = add_album(8)
    add_photo(photographer.id, album_id=album_id, created_at=days_ago(8))
    add_photo(photographer.id, album_id=album_id)
    add_archive(photographer.id, album_id, storage, ArchiveStatus.pending, ArchiveKind.jpeg)
    add_archive(photographer.id, album_id, storage, ArchiveStatus.building, ArchiveKind.raw)
    add_archive(photographer.id, album_id, storage, ArchiveStatus.failed, ArchiveKind.guest)

    job.delete(URL, headers=HEADERS)
    assert storage.objects == {}  # their previous files held the expired photo
    with session_scope() as db:
        left = db.execute(select(AlbumArchive.kind, AlbumArchive.status, AlbumArchive.s3_key)).all()
    pending = ArchiveStatus.pending
    assert set(left) == {(ArchiveKind.jpeg, pending, None), (ArchiveKind.raw, pending, None)}


def test_every_archive_goes_unless_somebody_may_need_it(job, photographer, add_photo, add_album, storage):
    """Nothing else has expired here: an archive takes room, and is built again on request."""
    idle, in_use, waited_for = add_album(1), add_album(1), add_album(1)
    for album_id in (idle, in_use, waited_for):
        add_photo(photographer.id, album_id=album_id)
    jpeg, raw, guest = ArchiveKind.jpeg, ArchiveKind.raw, ArchiveKind.guest
    ready, failed = ArchiveStatus.ready, ArchiveStatus.failed
    add_archive(photographer.id, idle, storage, ready, jpeg, hours=2)
    add_archive(photographer.id, idle, storage, ready, raw, hours=90, downloaded=2)
    add_archive(photographer.id, idle, storage, failed, guest, hours=2)
    kept = [
        add_archive(photographer.id, in_use, storage, ready, jpeg, hours=0.5),
        add_archive(photographer.id, in_use, storage, ready, raw, hours=90, downloaded=0.5),
        # The worker deletes this one when the new one is ready.
        add_archive(photographer.id, waited_for, storage, ArchiveStatus.building, jpeg, hours=90),
    ]
    assert job.delete(URL, headers=HEADERS).json == {**NOTHING, **DONE, "archives": 3}
    assert sorted(storage.objects) == sorted(kept) and count(AlbumArchive) == 3
    assert only("library.purged").detail["archives"] == 3
    assert job.delete(URL, headers=HEADERS).json == {**NOTHING, **DONE}


@pytest.mark.parametrize("use", [{"hours": 0.5}, {"hours": 90, "downloaded": 0.5}])
def test_a_file_another_archive_still_uses_stays(job, photographer, add_photo, add_album, storage, use):
    """The guests' archive and the JPEG one often hold the same photos: the worker gives them one file."""
    album_id = add_album(1)
    add_photo(photographer.id, album_id=album_id)
    ready, jpeg, guest = ArchiveStatus.ready, ArchiveKind.jpeg, ArchiveKind.guest
    add_archive(photographer.id, album_id, storage, ready, jpeg, hours=3, file="same")
    key = add_archive(photographer.id, album_id, storage, ready, guest, **use, file="same")

    assert job.delete(URL, headers=HEADERS).json == {**NOTHING, **DONE}  # no file went: nothing to count
    assert list(storage.objects) == [key]
    with session_scope() as db:
        assert db.scalars(select(AlbumArchive.kind)).all() == [guest]
        db.execute(update(AlbumArchive).values(built_at=days_ago(1), downloaded_at=None))
    assert job.delete(URL, headers=HEADERS).json == {**NOTHING, **DONE, "archives": 1}
    assert storage.objects == {} and count(AlbumArchive) == 0


@pytest.mark.parametrize("batch", [1, 2])
def test_a_shared_file_goes_with_the_last_archive_using_it(
    job, photographer, add_album, storage, monkeypatch, batch
):
    monkeypatch.setattr(expiry, "BATCH", batch)
    album_id = add_album(1)
    for kind in (ArchiveKind.jpeg, ArchiveKind.guest):
        add_archive(photographer.id, album_id, storage, kind=kind, hours=3, file="same")
    assert job.delete(URL, headers=HEADERS).json == {**NOTHING, **DONE, "archives": 1}
    assert storage.objects == {} and count(AlbumArchive) == 0


def test_archives_go_by_batches(job, photographer, add_photo, add_album, storage, monkeypatch):
    monkeypatch.setattr(expiry, "BATCH", 1)
    albums = [add_album(1) for _ in range(3)]
    keys = [add_archive(photographer.id, album_id, storage, hours=2) for album_id in albums]
    storage.refused = {keys[0]}
    answer = job.delete(URL, headers=HEADERS).json
    assert (answer["archives"], answer["refused"], answer["remaining"]) == (2, 1, False)
    assert job.delete(URL, headers=HEADERS).status_code == 502  # it is not forgotten
    storage.refused = set()
    assert job.delete(URL, headers=HEADERS).json["archives"] == 1
    assert storage.objects == {} and album_ids() == set(albums)


def test_archives_stay_on_an_instance_that_keeps_photos(app, configure, photographer, add_album, storage):
    configure(library_expired_token=TOKEN)
    key = add_archive(photographer.id, add_album(8), storage, hours=90)
    assert app.test_client().delete(URL, headers=HEADERS).json == {**NOTHING, **DONE}
    assert list(storage.objects) == [key]


def test_an_album_goes_with_the_files_no_row_knows(job, photographer, add_album, storage):
    """What a crash of the worker left in the folder of the album."""
    album_id = add_album(8)
    storage.objects[f"library/{photographer.id}/archives/{album_id}/lost.zip"] = 1
    assert job.delete(URL, headers=HEADERS).json["albums"] == 1
    assert storage.objects == {}


def test_every_photographer_is_treated_alike(job, photographer, make_photographer, add_photo, storage):
    """The same picture at two photographers' is two photos: one expires, the other stays with its files."""
    other = make_photographer()
    mine = add_photo(photographer.id, sha256="a" * 64, created_at=days_ago(8))
    theirs = add_photo(other.id, sha256="a" * 64)
    stored(storage, mine)
    kept = stored(storage, theirs)
    add_photo(other.id, created_at=days_ago(9))
    assert job.delete(URL, headers=HEADERS).json["photos"] == 2
    assert sorted(storage.objects) == sorted(kept)
    assert roll_ids(photographer.client) == [] and roll_ids(other.client) == [str(theirs.id)]


def test_the_import_log_outlives_the_photo(job, photographer, add_photo):
    photo = add_photo(photographer.id, created_at=days_ago(8))
    with session_scope() as db:
        db.add(
            ImportEvent(
                user_id=photographer.id,
                received_at=photo.received_at,
                file_name=photo.original_name,
                ftp_path=photo.ftp_path,
                size_bytes=1,
                outcome=ImportOutcome.stored,
                photo_id=photo.id,
            )
        )
    job.delete(URL, headers=HEADERS)
    with session_scope() as db:
        assert db.scalars(select(ImportEvent.photo_id)).all() == [None]


def test_a_full_batch_asks_for_another_call(job, photographer, add_photo, add_album, monkeypatch):
    monkeypatch.setattr(expiry, "BATCH", 1)
    monkeypatch.setattr(expiry, "PHOTOS_MAX", 2)
    monkeypatch.setattr(expiry, "ALBUMS_MAX", 1)
    albums = [add_album(8), add_album(9)]
    for age in (8, 10, 9):
        add_photo(photographer.id, album_id=albums[0], created_at=days_ago(age), size_bytes=age)

    answers = []
    while not answers or answers[-1]["remaining"]:
        answers.append(job.delete(URL, headers=HEADERS).json)
    first = {**DONE, "photos": 2, "albums": 0, "bytes": 19, "remaining": True}
    assert answers[0] == first  # the oldest first, and the albums once no photo is left
    assert sum(a["photos"] for a in answers) == 3 and sum(a["albums"] for a in answers) == 2
    assert count(Photo) == count(Album) == 0


def test_a_call_stops_when_its_time_is_up(job, photographer, add_photo, add_album, monkeypatch):
    """The web server would cut it. Each call still gets something done, so the job always ends."""
    monkeypatch.setattr(expiry, "BATCH", 1)
    monkeypatch.setattr(expiry, "BUDGET", 0)
    for age in (8, 9):
        add_photo(photographer.id, created_at=days_ago(age))
    answers = [job.delete(URL, headers=HEADERS).json for _ in range(2)]
    assert [(a["photos"], a["remaining"]) for a in answers] == [(1, True), (1, True)]


# -- at the same time ------------------------------------------------------------------


@pytest.fixture
def during(storage, monkeypatch):
    """Run something while the storage is deleting, before the purge has committed."""

    def _during(action) -> None:
        real = storage.try_delete

        def try_delete(keys):
            monkeypatch.setattr(storage, "try_delete", real)
            action()
            return real(keys)

        monkeypatch.setattr(storage, "try_delete", try_delete)

    return _during


def wait_for_a_lock(purge: Thread) -> None:
    waiting = text("SELECT count(*) FROM pg_locks WHERE NOT granted")
    deadline = time.monotonic() + 10
    with session_scope() as db:
        while not db.scalar(waiting):
            assert purge.is_alive() and time.monotonic() < deadline, "the purge did not wait"
            time.sleep(0.01)


def test_a_photo_sent_again_waits_for_the_end(job, photographer, add_photo, storage, during):
    """What the worker does (ingest.py `_record`): it must neither keep a photo whose original is going, nor log a
    duplicate of it. The wait makes it start again, once the photo is gone."""
    photo = add_photo(photographer.id, created_at=days_ago(8))
    stored(storage, photo)
    seen = []

    def sent_again():
        with pytest.raises(OperationalError, match="lock timeout"), session_scope() as db:
            db.execute(text("SET LOCAL lock_timeout = '100ms'"))
            again = insert(Photo).values(
                user_id=photographer.id,
                original_name=photo.original_name,
                ftp_path=photo.ftp_path,
                s3_key=photo.s3_key,
                format=photo.format,
                size_bytes=1,
                sha256=photo.sha256,
                received_at=days_ago(0),
            )
            seen.append(db.scalar(again.on_conflict_do_nothing().returning(Photo.id)))
            duplicated = select(Photo.id).where(Photo.user_id == photo.user_id, Photo.sha256 == photo.sha256)
            seen.append(db.scalar(duplicated.with_for_update(read=True, key_share=True)))

    during(sent_again)
    assert job.delete(URL, headers=HEADERS).json["photos"] == 1
    assert seen == [None]  # no second row while the first is there
    assert count(Photo) == 0 and storage.objects == {}


def test_an_archive_in_use_is_waited_for(job, photographer, add_photo, add_album, storage):
    """A download, a request or the worker holds its row for an instant: it holds an expired photo all the same."""
    album_id = add_album(8)
    add_photo(photographer.id, album_id=album_id, created_at=days_ago(8))
    add_photo(photographer.id, album_id=album_id)
    add_archive(photographer.id, album_id, storage)
    answers = []
    purge = Thread(target=lambda: answers.append(job.delete(URL, headers=HEADERS).json))
    with session_scope() as holder:
        holder.scalars(select(AlbumArchive).with_for_update()).one()
        purge.start()
        wait_for_a_lock(purge)
    purge.join(10)
    assert (answers[0]["photos"], answers[0]["archives"]) == (1, 1)
    assert storage.objects == {} and count(AlbumArchive) == 0


def test_the_worker_waits_before_it_reuses_a_file(job, photographer, add_photo, add_album, storage, during):
    """What the worker does (archives/archiver.py `_twin_size`): it must not point another archive at a file that is
    going. Once the wait is over, the archive it would have shared the file of is gone: it builds its own."""
    album_id = add_album(1)
    add_photo(photographer.id, album_id=album_id)
    jpeg, guest = ArchiveKind.jpeg, ArchiveKind.guest
    key = add_archive(photographer.id, album_id, storage, kind=jpeg, hours=3)
    with session_scope() as db:
        building = AlbumArchive(
            album_id=album_id, user_id=photographer.id, kind=guest, status=ArchiveStatus.building
        )
        db.add(building)
        db.flush()
        building_id = building.id
    same_file = (AlbumArchive.status == ArchiveStatus.ready) & (AlbumArchive.s3_key == key)
    twin = (
        select(AlbumArchive.kind)
        .where(AlbumArchive.album_id == album_id, (AlbumArchive.id == building_id) | same_file)
        .order_by(AlbumArchive.kind)
        .with_for_update()
    )
    waited = []

    def reuse():
        with pytest.raises(OperationalError, match="lock timeout"), session_scope() as db:
            db.execute(text("SET LOCAL lock_timeout = '100ms'"))
            db.scalars(twin).all()
        waited.append(True)

    during(reuse)
    assert job.delete(URL, headers=HEADERS).json["archives"] == 1
    assert waited == [True] and storage.objects == {}
    with session_scope() as db:
        assert db.scalars(twin).all() == [guest]


def test_archives_are_locked_in_the_same_order_by_all(job, photographer, add_photo, add_album, storage):
    """By kind within an album, like a live album that stops and the worker: otherwise each could hold what the other
    waits for."""
    album_id = add_album(8)
    add_photo(photographer.id, album_id=album_id, created_at=days_ago(8))
    for number, kind in ((2, ArchiveKind.jpeg), (1, ArchiveKind.guest)):  # the ids say the opposite
        add_archive(photographer.id, album_id, storage, kind=kind)
        with session_scope() as db:
            row = update(AlbumArchive).where(AlbumArchive.kind == kind)
            db.execute(row.values(id=uuid.UUID(int=number)))
    answers = []
    purge = Thread(target=lambda: answers.append(job.delete(URL, headers=HEADERS).json))
    with session_scope() as holder:
        locked = select(AlbumArchive.kind).with_for_update()
        holder.scalars(locked.where(AlbumArchive.kind == ArchiveKind.jpeg)).one()
        purge.start()
        wait_for_a_lock(purge)
        holder.execute(text("SET LOCAL lock_timeout = '1s'"))
        holder.scalars(locked.where(AlbumArchive.kind == ArchiveKind.guest)).one()
    purge.join(10)
    assert (answers[0]["photos"], answers[0]["archives"]) == (1, 2)


def test_two_purges_share_the_work(job, photographer, add_photo, storage, during, monkeypatch):
    monkeypatch.setattr(expiry, "BATCH", 2)
    for age in range(8, 11):
        stored(storage, add_photo(photographer.id, created_at=days_ago(age)))
    second = []
    during(lambda: second.append(job.delete(URL, headers=HEADERS).json))
    first = job.delete(URL, headers=HEADERS).json
    assert (first["photos"], second[0]["photos"]) == (2, 1)
    assert count(Photo) == 0 and storage.objects == {}


@pytest.mark.parametrize("change", ["goes live", "receives a photo"])
def test_an_album_used_at_the_last_moment_stays(job, photographer, add_photo, add_album, monkeypatch, change):
    album_id = add_album(8)
    recent = add_photo(photographer.id)
    due = expiry._albums_due

    def used_right_after(*args):
        found = due(*args)
        if change == "goes live":
            r = photographer.client.put("/api/me/live-album", json={"album_id": str(album_id)})
        else:
            r = photographer.client.post(
                f"/api/me/albums/{album_id}/photos/add", json={"ids": [str(recent.id)]}
            )
        assert r.status_code == 200
        return found

    monkeypatch.setattr(expiry, "_albums_due", used_right_after)
    assert job.delete(URL, headers=HEADERS).json == {**NOTHING, **DONE}
    assert album_ids() == {album_id}


# -- failures and audit ----------------------------------------------------------------


@pytest.mark.parametrize("failure", ["refused", "unreachable"])
def test_photos_stay_until_the_storage_deletes_them(
    job, photographer, add_photo, add_album, storage, monkeypatch, failure
):
    album_id = add_album(8)
    photo = add_photo(photographer.id, album_id=album_id, created_at=days_ago(8))
    keys = stored(storage, photo)
    with monkeypatch.context() as broken:
        if failure == "refused":
            broken.setattr(storage, "refused", set(keys))
        else:

            def unreachable(_keys):
                raise EndpointConnectionError(endpoint_url="http://s3.test")

            broken.setattr(storage, "try_delete", unreachable)
        r = job.delete(URL, headers=HEADERS)
    assert (r.status_code, r.json["error"]) == (502, "storage_backend")
    assert count(Photo) == 1 and album_ids() == {album_id}
    assert only("library.purged").outcome == "failure"

    assert job.delete(URL, headers=HEADERS).json["photos"] == 1  # the next call finishes the work
    assert storage.objects == {} and count(Photo) == 0


def test_a_refused_file_holds_back_its_photo_only(
    job, photographer, add_photo, add_album, storage, monkeypatch
):
    """Even at the head of the line, call after call: the others go, files and rows together."""
    monkeypatch.setattr(expiry, "BATCH", 1)
    album_id = add_album(8)
    photos = [add_photo(photographer.id, album_id=album_id, created_at=days_ago(age)) for age in (30, 20, 10)]
    for photo in photos:
        stored(storage, photo)
    add_archive(photographer.id, album_id, storage)
    storage.refused = {photos[0].s3_key}

    answer = job.delete(URL, headers=HEADERS).json
    assert (answer["photos"], answer["refused"], answer["remaining"]) == (2, 1, False)
    assert only("library.purged").detail["refused"] == 1
    assert list(storage.objects) == [photos[0].s3_key]
    assert count(Photo) == 1 and count(AlbumArchive) == 0 and album_ids() == {album_id}

    assert job.delete(URL, headers=HEADERS).status_code == 502  # nothing else to do: the job must fail
    storage.refused = set()
    assert job.delete(URL, headers=HEADERS).json["albums"] == 1
    assert storage.objects == {} and count(Photo) == 0


def test_an_outage_keeps_what_is_done(job, photographer, add_photo, storage, monkeypatch):
    monkeypatch.setattr(expiry, "BATCH", 1)
    for age in (8, 9):
        stored(storage, add_photo(photographer.id, created_at=days_ago(age)))
    real, calls = storage.try_delete, []

    def down_after_one(keys):
        calls.append(keys)
        if len(calls) > 1:
            raise EndpointConnectionError(endpoint_url="http://s3.test")
        return real(keys)

    monkeypatch.setattr(storage, "try_delete", down_after_one)
    answer = job.delete(URL, headers=HEADERS).json
    assert (answer["photos"], answer["remaining"]) == (1, True)
    assert count(Photo) == 1 and len(storage.objects) == 3  # the other photo, whole
    assert job.delete(URL, headers=HEADERS).status_code == 502  # still down: the job stops here


def test_a_refused_album_holds_back_no_other(job, photographer, add_album, storage, monkeypatch):
    monkeypatch.setattr(expiry, "ALBUMS_MAX", 1)
    oldest = add_album(30)
    for age in (20, 10):
        add_album(age)
    storage.refused = {add_archive(photographer.id, oldest, storage)}

    answers = [job.delete(URL, headers=HEADERS) for _ in range(3)]
    assert [(r.status_code, r.json.get("albums")) for r in answers] == [(200, 1), (200, 1), (502, None)]
    assert answers[0].json["refused"] == 1 and answers[0].json["remaining"]
    assert album_ids() == {oldest}


def test_an_album_stays_while_its_archives_do(job, photographer, add_album, storage):
    album_id = add_album(8)
    key = add_archive(photographer.id, album_id, storage)
    storage.refused = {key}
    assert job.delete(URL, headers=HEADERS).status_code == 502
    assert album_ids() == {album_id} and count(AlbumArchive) == 1


def test_a_purge_is_audited_with_counts_only(job, photographer, add_photo):
    job.delete(URL, headers=HEADERS)
    assert events("library.purged") == []  # nothing expired, nothing to tell
    add_photo(photographer.id, created_at=days_ago(8), size_bytes=10)
    job.delete(URL, headers=HEADERS)
    event = only("library.purged")
    assert (event.outcome, event.actor_login) == ("success", None)
    assert event.detail == {"photos": 1, "albums": 0, "archives": 0, "bytes": 10, "refused": 0}
