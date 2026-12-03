"""Photo files: owner (or admin) only, served as short-lived signed S3 redirects."""

import uuid
from urllib.parse import unquote

import pytest

from erclair_api.db.models import PhotoFormat, PhotoStatus
from erclair_api.routes.common import REDIRECT_MAX_AGE

ENDPOINTS = ["file", "thumb", "web"]


def redirect_target(response) -> str:
    assert response.status_code == 302, response.json
    assert response.headers["Cache-Control"] == f"private, max-age={REDIRECT_MAX_AGE}"
    return unquote(response.headers["Location"])


def test_original_is_served_inline_or_as_a_download(photographer, add_photo, storage):
    photo = add_photo(photographer.id, original_name="DSC00042.JPG")
    inline = redirect_target(photographer.client.get(f"/api/photos/{photo.id}/file"))
    assert inline.startswith(f"{storage.PUBLIC}/{photo.s3_key}?") and "disposition=inline" in inline
    download = redirect_target(photographer.client.get(f"/api/photos/{photo.id}/file?download=1"))
    assert 'attachment; filename="DSC00042.JPG"' in download


def test_derivatives_are_served_when_ready(photographer, add_photo):
    photo = add_photo(photographer.id, thumb_key="library/u/thumbs/t.jpg", web_key="library/u/web/w.jpg")
    assert "/library/u/thumbs/t.jpg?" in redirect_target(
        photographer.client.get(f"/api/photos/{photo.id}/thumb")
    )
    assert "/library/u/web/w.jpg?" in redirect_target(photographer.client.get(f"/api/photos/{photo.id}/web"))


def test_jpeg_falls_back_to_the_original_while_processing(photographer, add_photo):
    photo = add_photo(photographer.id, status=PhotoStatus.processing)
    for kind in ("thumb", "web"):
        assert f"/{photo.s3_key}?" in redirect_target(
            photographer.client.get(f"/api/photos/{photo.id}/{kind}")
        )


def test_web_size_falls_back_to_the_thumbnail(photographer, add_photo):
    """Small photos have no web size: the thumbnail is the largest derivative."""
    photo = add_photo(photographer.id, thumb_key="library/u/thumbs/t.jpg")
    assert "/library/u/thumbs/t.jpg?" in redirect_target(
        photographer.client.get(f"/api/photos/{photo.id}/web")
    )


def test_raw_without_preview_has_no_thumbnail(photographer, add_photo):
    """A RAW is never sent to the browser as a preview: no embedded JPEG means no thumbnail."""
    photo = add_photo(photographer.id, format=PhotoFormat.raw, status=PhotoStatus.failed)
    r = photographer.client.get(f"/api/photos/{photo.id}/thumb")
    assert (r.status_code, r.json["error"]) == (404, "not_found")
    assert redirect_target(photographer.client.get(f"/api/photos/{photo.id}/file?download=1"))


@pytest.mark.parametrize("kind", ENDPOINTS)
def test_foreign_photos_are_a_404(make_photographer, add_photo, kind):
    owner, intruder = make_photographer("Léa"), make_photographer("Hugo")
    photo = add_photo(owner.id, thumb_key="t", web_key="w")
    r = intruder.client.get(f"/api/photos/{photo.id}/{kind}")
    assert (r.status_code, r.json["error"]) == (404, "not_found")
    assert intruder.client.get(f"/api/photos/{uuid.uuid4()}/{kind}").status_code == 404


@pytest.mark.parametrize("kind", ENDPOINTS)
def test_admin_can_open_any_photo(admin, photographer, add_photo, kind):
    photo = add_photo(photographer.id, thumb_key="t", web_key="w")
    assert admin.get(f"/api/photos/{photo.id}/{kind}").status_code == 302


@pytest.mark.parametrize("kind", ENDPOINTS)
def test_anonymous_gets_a_401(app, photographer, add_photo, kind):
    photo = add_photo(photographer.id)
    assert app.test_client().get(f"/api/photos/{photo.id}/{kind}").status_code == 401


# -- deletion --------------------------------------------------------------------


def stored(storage, photo) -> list[str]:
    """Put a photo's objects in the fake bucket, the way the worker does."""
    sha, uid = photo.sha256, photo.user_id
    keys = [
        photo.s3_key,
        f"library/{uid}/thumbs/{sha[:2]}/{sha}.jpg",
        f"library/{uid}/web/{sha[:2]}/{sha}.jpg",
    ]
    for key in keys:
        storage.objects[key] = 1
    return keys


def roll_ids(client) -> list[str]:
    return [p["id"] for p in client.get("/api/me/albums/roll").json["photos"]]


def test_deleting_photos_removes_rows_and_every_stored_object(photographer, add_photo, storage):
    doomed = [add_photo(photographer.id) for _ in range(2)]
    kept = add_photo(photographer.id)
    keys = [k for p in doomed for k in stored(storage, p)]
    kept_keys = stored(storage, kept)

    r = photographer.client.post("/api/me/photos/delete", json={"ids": [str(p.id) for p in doomed]})
    assert (r.status_code, r.json) == (200, {"deleted": 2})
    assert roll_ids(photographer.client) == [str(kept.id)]
    assert sorted(storage.objects) == sorted(kept_keys)
    assert not set(keys) & set(storage.objects)
    assert photographer.client.get(f"/api/photos/{doomed[0].id}/file").status_code == 404


def test_deleting_a_photo_still_processing_also_removes_its_future_derivatives(
    photographer, add_photo, storage
):
    """The worker may be writing the thumbnail right now: its deterministic keys are deleted too."""
    photo = add_photo(photographer.id, status=PhotoStatus.processing)
    r = photographer.client.post("/api/me/photos/delete", json={"ids": [str(photo.id)]})
    assert r.json == {"deleted": 1}
    sha = photo.sha256
    assert f"library/{photographer.id}/thumbs/{sha[:2]}/{sha}.jpg" in storage.deleted_keys
    assert f"library/{photographer.id}/web/{sha[:2]}/{sha}.jpg" in storage.deleted_keys


def test_photos_of_others_and_unknown_ids_are_ignored(make_photographer, add_photo, storage):
    owner, intruder = make_photographer("Léa"), make_photographer("Hugo")
    photo = add_photo(owner.id)
    stored(storage, photo)
    ids = [str(photo.id), str(uuid.uuid4())]
    assert intruder.client.post("/api/me/photos/delete", json={"ids": ids}).json == {"deleted": 0}
    assert roll_ids(owner.client) == [str(photo.id)]
    assert storage.deleted_keys == []
    # Deleting twice is harmless.
    assert owner.client.post("/api/me/photos/delete", json={"ids": ids}).json == {"deleted": 1}
    assert owner.client.post("/api/me/photos/delete", json={"ids": ids}).json == {"deleted": 0}


def test_deleting_the_cover_of_an_album_keeps_the_album(photographer, add_photo):
    album = photographer.client.post("/api/me/albums", json={"name": "Gala"}).json
    older = add_photo(photographer.id, album_id=uuid.UUID(album["id"]))
    cover = add_photo(photographer.id, album_id=uuid.UUID(album["id"]))
    photographer.client.post("/api/me/photos/delete", json={"ids": [str(cover.id)]})
    (summary,) = photographer.client.get("/api/me/albums").json["albums"]
    assert summary["count"] == 1 and summary["cover"]["id"] == str(older.id)


@pytest.mark.parametrize(
    "body",
    [{}, {"ids": []}, {"ids": ["not-a-uuid"]}, {"ids": [str(uuid.uuid4()) for _ in range(501)]}],
)
def test_delete_validates_the_ids(photographer, body):
    r = photographer.client.post("/api/me/photos/delete", json=body)
    assert (r.status_code, r.json["error"], r.json["field"]) == (400, "invalid_input", "ids")


def test_delete_needs_a_session_and_json(app, photographer, add_photo):
    photo = add_photo(photographer.id)
    anonymous = app.test_client().post("/api/me/photos/delete", json={"ids": [str(photo.id)]})
    assert anonymous.status_code == 401
    form = photographer.client.post("/api/me/photos/delete", data={"ids": str(photo.id)})
    assert form.status_code == 415
    assert roll_ids(photographer.client) == [str(photo.id)]


def test_original_is_streamed_for_the_owner_only(make_photographer, add_photo):
    owner, other = make_photographer("Léa Dupont"), make_photographer("Max Martin")
    photo = add_photo(owner.id)
    r = owner.client.get(f"/api/photos/{photo.id}/original")
    assert (
        r.status_code == 200
        and r.data.startswith(b"\xff\xd8")
        and r.headers["Cache-Control"] == "private, no-store"
    )
    assert other.client.get(f"/api/photos/{photo.id}/original").status_code == 404


def test_removing_photos_from_an_album_sends_them_to_the_roll(photographer, add_photo):
    album = photographer.client.post("/api/me/albums", json={"name": "Wedding"}).json["id"]
    inside = [add_photo(photographer.id, album_id=uuid.UUID(album)) for _ in range(2)]
    stay = add_photo(photographer.id, album_id=uuid.UUID(album))
    ids = [str(p.id) for p in inside]

    r = photographer.client.post(f"/api/me/albums/{album}/photos/remove", json={"ids": ids})
    assert (r.status_code, r.json) == (200, {"removed": 2})
    assert sorted(roll_ids(photographer.client)) == sorted(ids)
    left = [p["id"] for p in photographer.client.get(f"/api/me/albums/{album}").json["photos"]]
    assert left == [str(stay.id)]
    assert photographer.client.post(f"/api/me/albums/{album}/photos/remove", json={"ids": ids}).json == {
        "removed": 0
    }


def test_removing_from_an_album_ignores_foreign_photos_and_albums(make_photographer, add_photo):
    owner, intruder = make_photographer(), make_photographer()
    album = owner.client.post("/api/me/albums", json={"name": "Mine"}).json["id"]
    photo = add_photo(owner.id, album_id=uuid.UUID(album))
    body = {"ids": [str(photo.id)]}

    assert intruder.client.post(f"/api/me/albums/{album}/photos/remove", json=body).status_code == 404
    other = intruder.client.post("/api/me/albums", json={"name": "Other"}).json["id"]
    assert intruder.client.post(f"/api/me/albums/{other}/photos/remove", json=body).json == {"removed": 0}
    assert owner.client.get(f"/api/me/albums/{album}").json["photos"][0]["id"] == str(photo.id)


def test_adding_roll_photos_to_an_album_moves_them(photographer, add_photo):
    album = photographer.client.post("/api/me/albums", json={"name": "Wedding"}).json["id"]
    other = photographer.client.post("/api/me/albums", json={"name": "Other"}).json["id"]
    moving = [add_photo(photographer.id) for _ in range(2)]
    stays = add_photo(photographer.id)
    filed = add_photo(photographer.id, album_id=uuid.UUID(other))
    ids = [str(p.id) for p in [*moving, filed]]

    r = photographer.client.post(f"/api/me/albums/{album}/photos/add", json={"ids": ids})
    assert (r.status_code, r.json) == (200, {"added": 2})  # a photo already in an album is not stolen
    inside = [p["id"] for p in photographer.client.get(f"/api/me/albums/{album}").json["photos"]]
    assert sorted(inside) == sorted(str(p.id) for p in moving)
    assert roll_ids(photographer.client) == [str(stays.id)]
    assert photographer.client.get(f"/api/me/albums/{other}").json["photos"][0]["id"] == str(filed.id)


def test_adding_to_an_album_ignores_foreign_photos_and_albums(make_photographer, add_photo):
    owner, intruder = make_photographer(), make_photographer()
    album = owner.client.post("/api/me/albums", json={"name": "Mine"}).json["id"]
    photo = add_photo(owner.id)
    mine = intruder.client.post("/api/me/albums", json={"name": "Other"}).json["id"]
    body = {"ids": [str(photo.id)]}

    assert intruder.client.post(f"/api/me/albums/{album}/photos/add", json=body).status_code == 404
    assert intruder.client.post(f"/api/me/albums/{mine}/photos/add", json=body).json == {"added": 0}
    assert roll_ids(owner.client) == [str(photo.id)]
