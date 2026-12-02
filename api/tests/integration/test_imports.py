"""The import log: uploads grouped into imports, their files, filters and isolation."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from erclair_api.db import session_scope
from erclair_api.db.models import ImportEvent, ImportOutcome, Photo, PhotoStatus

T0 = datetime(2026, 11, 14, 14, 0, tzinfo=UTC)


@pytest.fixture
def log_upload() -> Callable[..., ImportEvent]:
    """Insert an import_events row the way the worker does."""
    counter = iter(range(1, 100_000))

    def _log(user_id: uuid.UUID, at: datetime, outcome=ImportOutcome.stored, photo: Photo | None = None, **f):
        n = next(counter)
        name = photo.original_name if photo else f"F{n:04d}.JPG"
        values = {
            "user_id": user_id,
            "received_at": at,
            "file_name": name,
            "ftp_path": f"/DCIM/{name}",
            "size_bytes": 1000,
            "outcome": outcome,
            "stored_bytes": 1000 if outcome == ImportOutcome.stored else None,
            "photo_id": photo.id if photo else None,
            **f,
        }
        with session_scope() as db:
            event = ImportEvent(**values)
            db.add(event)
            db.flush()
        return event

    return _log


def test_uploads_are_grouped_into_imports_split_by_pauses(photographer, add_photo, log_upload):
    client = photographer.client
    album = client.post("/api/me/albums", json={"name": "Mariage Claire & Tom"}).json
    # Wedding: 14:00 -> 14:20, every gap under 15 min.
    for minute, model in ((0, "ILCE-7M4"), (10, "ILCE-7M4"), (20, "EOS R6")):
        at = T0 + timedelta(minutes=minute)
        make = "SONY" if model.startswith("ILCE") else "Canon"
        photo = add_photo(
            photographer.id,
            received_at=at,
            album_id=uuid.UUID(album["id"]),
            camera_make=make,
            camera_model=model,
        )
        log_upload(photographer.id, at, photo=photo, stored_bytes=400)
    log_upload(photographer.id, T0 + timedelta(minutes=21), ImportOutcome.duplicate)
    log_upload(photographer.id, T0 + timedelta(minutes=22), ImportOutcome.rejected, reason="unsupported")
    # Same evening, after a 40 min pause: a second import, into the camera roll, still processing.
    later = T0 + timedelta(hours=1, minutes=2)
    log_upload(
        photographer.id,
        later,
        photo=add_photo(photographer.id, received_at=later, status=PhotoStatus.processing),
    )

    body = client.get("/api/me/imports").json
    assert body["gap_minutes"] == 15 and body["next_before"] is None
    evening, wedding = body["imports"]
    assert (evening["started_at"], evening["ended_at"]) == (later.isoformat(), later.isoformat())
    assert evening["in_roll"] and evening["albums"] == [] and evening["counts"]["processing"] == 1
    assert not evening["live"]  # 2026: long over

    assert wedding["started_at"] == T0.isoformat()
    assert wedding["ended_at"] == (T0 + timedelta(minutes=22)).isoformat()
    assert wedding["counts"] == {
        "total": 5, "stored": 3, "duplicate": 1, "rejected": 1, "fitted": 3,
        "deleted": 0, "processing": 0, "failed": 0,
    }  # fmt: skip
    assert wedding["received_bytes"] == 5000 and wedding["stored_bytes"] == 1200
    assert wedding["cameras"] == ["Canon EOS R6", "Sony ILCE-7M4"]
    assert wedding["albums"] == [{"id": album["id"], "name": "Mariage Claire & Tom"}]
    assert not wedding["in_roll"]
    assert [p["received_at"] for p in wedding["previews"]] == [
        (T0 + timedelta(minutes=m)).isoformat() for m in (20, 10, 0)
    ]  # newest first

    # The space page shows the latest files, and the imports they belong to.
    space = client.get("/api/me/space").json
    assert [i["id"] for i in space["imports"]] == [evening["id"], wedding["id"]]
    feed = space["recent_files"]
    assert [f["outcome"] for f in feed[:3]] == ["stored", "rejected", "duplicate"]
    assert feed[0]["photo"]["status"] == "processing" and feed[0]["album"] is None
    assert feed[-1]["album"] == "Mariage Claire & Tom"


def test_import_files_are_paged_and_filtered(photographer, add_photo, log_upload):
    client = photographer.client
    first = None
    for i in range(5):
        at = T0 + timedelta(minutes=i)
        event = log_upload(photographer.id, at, photo=add_photo(photographer.id, received_at=at))
        first = first or event
    log_upload(photographer.id, T0 + timedelta(minutes=6), ImportOutcome.rejected, reason="mismatch")
    log_upload(photographer.id, T0 + timedelta(hours=2))  # another import: never listed below

    url = f"/api/me/imports/{first.id}/files"
    page = client.get(f"{url}?limit=4").json
    assert [f["outcome"] for f in page["files"]] == ["rejected", "stored", "stored", "stored"]
    rejected = page["files"][0]
    assert rejected["reason"] == "mismatch" and rejected["photo"] is None and rejected["album"] is None
    assert page["files"][1]["photo"]["received_at"] == (T0 + timedelta(minutes=4)).isoformat()
    rest = client.get(f"{url}?limit=4&cursor={page['next_cursor']}").json
    assert len(rest["files"]) == 2 and rest["next_cursor"] is None

    only = client.get(f"{url}?outcome=rejected").json["files"]
    assert [f["name"] for f in only] == [rejected["name"]]
    assert client.get(f"{url}?outcome=nope").json["field"] == "outcome"
    assert client.get(f"{url}?cursor=garbage").json["error"] == "invalid_cursor"
    assert client.get("/api/me/imports?before=garbage").json["error"] == "invalid_cursor"


def test_deleted_photo_stays_in_the_log(photographer, add_photo, log_upload):
    photo = add_photo(photographer.id, received_at=T0)
    event = log_upload(photographer.id, T0, photo=photo)
    r = photographer.client.post("/api/me/photos/delete", json={"ids": [str(photo.id)]})
    assert r.json["deleted"] == 1
    (imp,) = photographer.client.get("/api/me/imports").json["imports"]
    assert imp["counts"]["deleted"] == 1 and imp["previews"] == []
    (file,) = photographer.client.get(f"/api/me/imports/{event.id}/files").json["files"]
    assert file["outcome"] == "stored" and file["photo"] is None


def test_recent_import_is_live(photographer, log_upload):
    log_upload(photographer.id, datetime.now(UTC) - timedelta(minutes=2))
    (imp,) = photographer.client.get("/api/me/imports").json["imports"]
    assert imp["live"]


def test_imports_are_paged_by_start_time(photographer, log_upload):
    for h in range(3):
        log_upload(photographer.id, T0 + timedelta(hours=h))
    page = photographer.client.get("/api/me/imports?limit=2").json
    assert len(page["imports"]) == 2 and page["next_before"]
    older = photographer.client.get(f"/api/me/imports?limit=2&before={page['next_before']}").json
    assert [i["started_at"] for i in older["imports"]] == [T0.isoformat()] and older["next_before"] is None


def test_imports_are_private(make_photographer, admin, log_upload):
    lea, tom = make_photographer(), make_photographer()
    event = log_upload(lea.id, T0)
    assert tom.client.get("/api/me/imports").json["imports"] == []
    assert tom.client.get(f"/api/me/imports/{event.id}/files").status_code == 404
    assert tom.client.get(f"/api/admin/users/{lea.id}/imports").status_code == 403
    # The admin sees a photographer's log from their page.
    assert len(admin.get(f"/api/admin/users/{lea.id}/imports").json["imports"]) == 1
    assert len(admin.get(f"/api/admin/users/{lea.id}/imports/{event.id}/files").json["files"]) == 1
