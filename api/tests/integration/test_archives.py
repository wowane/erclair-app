"""Albums as .zip archives: asked for by the photographer, a stopped live album or a guest; built by the worker
(simulated here: `finish`), downloaded through a signed URL."""

import uuid
from datetime import datetime, timedelta
from urllib.parse import unquote

import pytest
from sqlalchemy import func, select

from erclair_api.db import session_scope
from erclair_api.db.models import AlbumArchive, ArchiveKind, ArchiveStatus, AuditEvent, Photo, PhotoFormat
from erclair_api.library import archives


def create_album(client, name="Mariage Claire & Tom", live=False) -> str:
    r = client.post("/api/me/albums", json={"name": name, "live": live})
    assert r.status_code == 201, r.json
    return r.json["id"]


def rows(album_id: str) -> dict[str, AlbumArchive]:
    with session_scope() as db:
        found = db.scalars(select(AlbumArchive).where(AlbumArchive.album_id == uuid.UUID(album_id))).all()
        db.expunge_all()
        return {r.kind.value: r for r in found}


def db_now() -> datetime:
    """Postgres' clock: it sets `not_before`, and may run a little apart from the test's."""
    with session_scope() as db:
        return db.scalar(select(func.now()))


def finish(album_id: str, kind: str, size: int = 4096) -> str:
    """What the worker does once it has written the archive. Returns its key."""
    with session_scope() as db:
        row = db.scalar(
            select(AlbumArchive).where(
                AlbumArchive.album_id == uuid.UUID(album_id), AlbumArchive.kind == kind
            )
        )
        assert row is not None
        photos = db.scalars(select(Photo).where(Photo.album_id == uuid.UUID(album_id))).all()
        fingerprint = archives.fingerprint(archives.content(ArchiveKind(kind), photos))
        row.status = ArchiveStatus.ready
        row.fingerprint = fingerprint
        row.s3_key = f"library/{row.user_id}/archives/{album_id}/{fingerprint}.zip"
        row.size_bytes = size
        row.file_count = len(photos)
        row.built_at = func.now()
        return row.s3_key


@pytest.fixture
def album(photographer, add_photo) -> str:
    """Two JPEGs and a RAW, all with their thumbnail."""
    album_id = create_album(photographer.client)
    for fmt in (PhotoFormat.jpeg, PhotoFormat.jpeg, PhotoFormat.raw):
        add_photo(photographer.id, album_id=uuid.UUID(album_id), format=fmt, thumb_key="t", web_key="w")
    return album_id


def by_kind(client, album_id: str) -> dict[str, dict]:
    r = client.get(f"/api/me/albums/{album_id}/archives")
    assert r.status_code == 200, r.json
    return {a["kind"]: a for a in r.json["archives"]}


# -- the photographer --------------------------------------------------------------------


def test_an_album_offers_one_archive_per_format_it_holds(photographer, album, add_photo):
    found = by_kind(photographer.client, album)
    assert set(found) == {"jpeg", "raw"}
    assert found["jpeg"] == {
        "kind": "jpeg",
        "state": "none",
        "count": 2,
        "estimated_bytes": found["jpeg"]["estimated_bytes"],
        "size_bytes": None,
        "built_at": None,
        "progress": None,
    }
    assert found["jpeg"]["estimated_bytes"] > 2000 and found["raw"]["count"] == 1
    jpeg_only = create_album(photographer.client, "Portraits")
    add_photo(photographer.id, album_id=uuid.UUID(jpeg_only))
    assert set(by_kind(photographer.client, jpeg_only)) == {"jpeg"}
    assert by_kind(photographer.client, create_album(photographer.client, "Empty")) == {}


def test_the_camera_roll_has_no_archive(photographer):
    assert photographer.client.get("/api/me/albums/roll/archives").status_code == 404
    assert photographer.client.post("/api/me/albums/roll/archives/jpeg", json={}).status_code == 404


def test_another_photographers_album_is_not_found(make_photographer, album, photographer):
    other = make_photographer("Hugo").client
    assert other.get(f"/api/me/albums/{album}/archives").status_code == 404
    assert other.post(f"/api/me/albums/{album}/archives/jpeg", json={}).status_code == 404
    assert other.get(f"/api/me/albums/{album}/archives/jpeg/download").status_code == 404
    assert rows(album) == {}


def test_asking_prepares_it_once(photographer, album):
    r = photographer.client.post(f"/api/me/albums/{album}/archives/jpeg", json={})
    assert r.status_code == 202
    assert {a["kind"]: a["state"] for a in r.json["archives"]} == {"jpeg": "preparing", "raw": "none"}
    first = rows(album)["jpeg"]
    assert first.status == ArchiveStatus.pending
    assert first.not_before <= db_now()  # on demand: right away
    photographer.client.post(f"/api/me/albums/{album}/archives/jpeg", json={})
    assert list(rows(album)) == ["jpeg"] and rows(album)["jpeg"].id == first.id


def test_only_the_photographers_formats_can_be_asked_for(photographer, album):
    assert photographer.client.post(f"/api/me/albums/{album}/archives/guest", json={}).status_code == 404
    assert photographer.client.get(f"/api/me/albums/{album}/archives/guest/download").status_code == 404


def test_an_archive_without_photos_of_its_format_is_refused(photographer, add_photo):
    album_id = create_album(photographer.client, "Portraits")
    add_photo(photographer.id, album_id=uuid.UUID(album_id))
    r = photographer.client.post(f"/api/me/albums/{album_id}/archives/raw", json={})
    assert (r.status_code, r.json["error"]) == (409, "archive_empty")


def test_a_ready_archive_is_downloaded_through_a_signed_url_and_audited(photographer, album):
    photographer.client.post(f"/api/me/albums/{album}/archives/raw", json={})
    r = photographer.client.get(f"/api/me/albums/{album}/archives/raw/download")
    assert (r.status_code, r.json["error"]) == (409, "archive_not_ready")
    key = finish(album, "raw", size=987654)
    found = by_kind(photographer.client, album)["raw"]
    assert (found["state"], found["size_bytes"]) == ("ready", 987654) and found["built_at"]
    r = photographer.client.get(f"/api/me/albums/{album}/archives/raw/download")
    location = unquote(r.headers["Location"])
    assert r.status_code == 302 and f"/{key}?" in location
    assert 'filename="Mariage Claire & Tom - RAW.zip"' in location
    assert rows(album)["raw"].downloaded_at is not None  # the retention counts from here
    with session_scope() as db:
        event = db.scalar(select(AuditEvent).where(AuditEvent.action == "album.downloaded"))
        assert event is not None and event.detail == {"album_id": album, "kind": "raw"}


def test_an_archive_is_stale_once_the_album_changes_and_is_never_served_then(photographer, album, add_photo):
    photographer.client.post(f"/api/me/albums/{album}/archives/jpeg", json={})
    key = finish(album, "jpeg")
    add_photo(photographer.id, album_id=uuid.UUID(album))
    assert by_kind(photographer.client, album)["jpeg"]["state"] == "stale"
    assert photographer.client.get(f"/api/me/albums/{album}/archives/jpeg/download").status_code == 409
    photographer.client.post(f"/api/me/albums/{album}/archives/jpeg", json={})
    row = rows(album)["jpeg"]
    assert row.status == ArchiveStatus.pending and row.s3_key == key  # kept for the worker to replace


def test_removing_a_photo_makes_it_stale_too(photographer, album):
    photographer.client.post(f"/api/me/albums/{album}/archives/jpeg", json={})
    finish(album, "jpeg")
    with session_scope() as db:
        photo_id = db.scalar(
            select(Photo.id)
            .where(Photo.album_id == uuid.UUID(album), Photo.format == PhotoFormat.jpeg)
            .limit(1)
        )
    photographer.client.post(f"/api/me/albums/{album}/photos/remove", json={"ids": [str(photo_id)]})
    assert by_kind(photographer.client, album)["jpeg"]["state"] == "stale"


def test_asking_for_an_up_to_date_archive_changes_nothing(photographer, album):
    photographer.client.post(f"/api/me/albums/{album}/archives/jpeg", json={})
    finish(album, "jpeg")
    photographer.client.post(f"/api/me/albums/{album}/archives/jpeg", json={})
    assert rows(album)["jpeg"].status == ArchiveStatus.ready


def test_a_failed_archive_can_be_asked_for_again(photographer, album):
    photographer.client.post(f"/api/me/albums/{album}/archives/jpeg", json={})
    with session_scope() as db:
        db.execute(AlbumArchive.__table__.update().values(status=ArchiveStatus.failed))
    assert by_kind(photographer.client, album)["jpeg"]["state"] == "failed"
    photographer.client.post(f"/api/me/albums/{album}/archives/jpeg", json={})
    assert rows(album)["jpeg"].status == ArchiveStatus.pending


def test_progress_is_shown_while_building(photographer, album):
    photographer.client.post(f"/api/me/albums/{album}/archives/jpeg", json={})
    with session_scope() as db:
        db.execute(
            AlbumArchive.__table__.update().values(status=ArchiveStatus.building, file_count=2, done_files=1)
        )
    found = by_kind(photographer.client, album)["jpeg"]
    assert (found["state"], found["progress"]) == ("preparing", {"done": 1, "total": 2})


# -- when a live album stops -------------------------------------------------------------


def test_stopping_the_live_prepares_the_archives_once_the_last_photos_are_in(photographer, add_photo):
    album_id = create_album(photographer.client, live=True)
    add_photo(photographer.id, album_id=uuid.UUID(album_id))
    add_photo(photographer.id, album_id=uuid.UUID(album_id), format=PhotoFormat.raw)
    assert rows(album_id) == {}  # nothing while live
    photographer.client.put("/api/me/live-album", json={"album_id": None})
    found = rows(album_id)
    assert set(found) == {"jpeg", "raw"}  # not shared: no guests' archive
    wait = found["jpeg"].not_before - db_now()
    assert timedelta(minutes=1) < wait <= archives.LIVE_SETTLE


def test_a_shared_live_album_also_prepares_the_guests_archive(photographer, add_photo):
    album_id = create_album(photographer.client, live=True)
    add_photo(photographer.id, album_id=uuid.UUID(album_id), thumb_key="t")
    photographer.client.put(f"/api/me/albums/{album_id}/share", json={})
    photographer.client.put("/api/me/live-album", json={"album_id": None})
    assert set(rows(album_id)) == {"jpeg", "guest"}


def test_starting_another_live_album_closes_the_previous_one(photographer, add_photo):
    first = create_album(photographer.client, "Ceremony", live=True)
    add_photo(photographer.id, album_id=uuid.UUID(first))
    second = create_album(photographer.client, "Party")
    photographer.client.put("/api/me/live-album", json={"album_id": second})
    assert set(rows(first)) == {"jpeg"} and rows(second) == {}
    photographer.client.put("/api/me/live-album", json={"album_id": second})  # already live: nothing stops
    assert rows(second) == {}


def test_creating_a_live_album_closes_the_previous_one(photographer, add_photo):
    first = create_album(photographer.client, "Ceremony", live=True)
    add_photo(photographer.id, album_id=uuid.UUID(first))
    create_album(photographer.client, "Party", live=True)
    assert set(rows(first)) == {"jpeg"}


def test_an_empty_live_album_stops_without_archive(photographer):
    album_id = create_album(photographer.client, live=True)
    photographer.client.put("/api/me/live-album", json={"album_id": None})
    assert rows(album_id) == {}


def test_deleting_an_album_deletes_its_archives(photographer, album, storage):
    photographer.client.post(f"/api/me/albums/{album}/archives/jpeg", json={})
    key = finish(album, "jpeg")
    storage.objects[key] = 4096
    assert photographer.client.delete(f"/api/me/albums/{album}").status_code == 204
    assert key not in storage.objects
    assert f"library/{photographer.id}/archives/{album}/" in storage.deleted_prefixes
    assert rows(album) == {}


# -- guests ------------------------------------------------------------------------------


@pytest.fixture
def guest(app):
    return app.test_client()


def shared(photographer, album_id: str, **body) -> str:
    r = photographer.client.put(f"/api/me/albums/{album_id}/share", json=body)
    assert r.status_code == 200, r.json
    return r.json["slug"]


def test_guests_get_one_archive_without_raw(photographer, album, guest):
    slug = shared(photographer, album)
    r = guest.get(f"/api/public/albums/{slug}/archive")
    assert r.status_code == 200
    # The two JPEGs, and the RAW as its web size (no JPEG twin: the names differ).
    assert (r.json["archive"]["kind"], r.json["archive"]["state"], r.json["archive"]["count"]) == (
        "guest",
        "none",
        3,
    )
    r = guest.post(f"/api/public/albums/{slug}/archive", json={})
    assert r.status_code == 202 and r.json["archive"]["state"] == "preparing"
    guest.post(f"/api/public/albums/{slug}/archive", json={})  # a second guest, same request
    assert list(rows(album)) == ["guest"]
    assert guest.get(f"/api/public/albums/{slug}/archive/download").json["error"] == "archive_not_ready"
    key = finish(album, "guest")
    r = guest.get(f"/api/public/albums/{slug}/archive/download")
    location = unquote(r.headers["Location"])
    assert r.status_code == 302 and f"/{key}?" in location
    assert 'filename="Mariage Claire & Tom.zip"' in location


def test_guests_cannot_reach_the_photographers_archives(photographer, album, guest):
    photographer.client.post(f"/api/me/albums/{album}/archives/raw", json={})
    finish(album, "raw")
    shared(photographer, album)
    assert guest.get(f"/api/me/albums/{album}/archives/raw/download").status_code == 401


def test_photos_without_thumbnail_are_not_in_the_guests_archive(photographer, add_photo, guest):
    album_id = create_album(photographer.client)
    add_photo(photographer.id, album_id=uuid.UUID(album_id))  # still processing for guests: no thumbnail
    slug = shared(photographer, album_id)
    assert guest.get(f"/api/public/albums/{slug}/archive").json == {"archive": None}
    r = guest.post(f"/api/public/albums/{slug}/archive", json={})
    assert (r.status_code, r.json["error"]) == (409, "archive_empty")


def test_a_locked_album_keeps_its_archive_locked(photographer, album, guest):
    slug = shared(photographer, album, password="claire2026")
    for r in (
        guest.get(f"/api/public/albums/{slug}/archive"),
        guest.post(f"/api/public/albums/{slug}/archive", json={}),
    ):
        assert (r.status_code, r.json["error"]) == (401, "album_locked")
    assert guest.get(f"/api/public/albums/{slug}/archive/download").status_code == 401
    assert rows(album) == {}
    guest.post(f"/api/public/albums/{slug}/unlock", json={"password": "claire2026"})
    assert guest.get(f"/api/public/albums/{slug}/archive").status_code == 200


def test_guests_cannot_start_an_archive_while_the_album_is_live(photographer, add_photo, guest):
    album_id = create_album(photographer.client, live=True)
    add_photo(photographer.id, album_id=uuid.UUID(album_id), thumb_key="t")
    slug = shared(photographer, album_id)
    assert guest.get(f"/api/public/albums/{slug}/archive").json["archive"]["state"] == "none"
    r = guest.post(f"/api/public/albums/{slug}/archive", json={})
    assert (r.status_code, r.json["error"]) == (409, "album_live")
    assert rows(album_id) == {}
    photographer.client.put("/api/me/live-album", json={"album_id": None})
    assert rows(album_id)["guest"].status == ArchiveStatus.pending  # prepared when the live stops


def test_an_unshared_album_has_no_guest_archive(photographer, album, guest):
    slug = shared(photographer, album)
    guest.post(f"/api/public/albums/{slug}/archive", json={})
    finish(album, "guest")
    photographer.client.delete(f"/api/me/albums/{album}/share")
    assert guest.get(f"/api/public/albums/{slug}/archive").status_code == 404
    assert guest.get(f"/api/public/albums/{slug}/archive/download").status_code == 404
