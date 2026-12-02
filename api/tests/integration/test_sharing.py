"""Shared albums: a public link /a/<slug>, optionally behind a password, derivatives only."""

import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import unquote

import pytest

from erclair_api.db.models import PhotoFormat, PhotoStatus
from erclair_api.library import sharing
from erclair_api.library.sharing import ACCESS_COOKIE_PREFIX


def create_album(client, name="Mariage Claire & Tom", live=False) -> dict:
    r = client.post("/api/me/albums", json={"name": name, "live": live})
    assert r.status_code == 201, r.json
    return r.json


def share(client, album_id, **body):
    return client.put(f"/api/me/albums/{album_id}/share", json=body)


@pytest.fixture
def guest(app):
    """A browser with no session at all."""
    return app.test_client()


@pytest.fixture
def shared(photographer, add_photo):
    """An album shared without password, holding one ready photo."""
    album = create_album(photographer.client)
    photo = add_photo(
        photographer.id,
        album_id=uuid.UUID(album["id"]),
        thumb_key="library/u/thumbs/t.jpg",
        web_key="library/u/web/w.jpg",
        original_name="DSC00042.ARW",
        format=PhotoFormat.raw,
    )
    assert share(photographer.client, album["id"]).status_code == 200
    return album, photo


def test_sharing_derives_a_readable_slug_and_numbers_duplicates(make_photographer):
    lea, hugo = make_photographer("Léa"), make_photographer("Hugo")
    first = create_album(lea.client, "  Mariage Claire & Tom ")
    assert share(lea.client, first["id"]).json == {"slug": "mariage-claire-tom", "protected": False}
    second = create_album(hugo.client, "Mariage Claire & Tom")  # slugs are unique per instance
    assert share(hugo.client, second["id"]).json["slug"] == "mariage-claire-tom-2"
    # Sharing again keeps the address.
    assert share(lea.client, first["id"]).json["slug"] == "mariage-claire-tom"
    listed = lea.client.get("/api/me/albums").json["albums"][0]
    assert listed["share"] == {"slug": "mariage-claire-tom", "protected": False}


def test_a_derived_slug_claimed_meanwhile_gets_the_next_number(make_photographer, monkeypatch):
    lea, hugo = make_photographer("Léa"), make_photographer("Hugo")
    assert share(lea.client, create_album(lea.client)["id"]).status_code == 200
    album = create_album(hugo.client)
    free_slug = sharing._free_slug
    # Two albums of the same name shared at once: the first look for a free address is already stale.
    stale = iter(["mariage-claire-tom"])
    monkeypatch.setattr(sharing, "_free_slug", lambda db, base: next(stale, None) or free_slug(db, base))
    r = share(hugo.client, album["id"], password="claire2026")
    assert (r.status_code, r.json) == (200, {"slug": "mariage-claire-tom-2", "protected": True})


def test_custom_slug_is_validated_and_unique(make_photographer):
    lea, hugo = make_photographer("Léa"), make_photographer("Hugo")
    album = create_album(lea.client)
    assert share(lea.client, album["id"], slug=" Claire-Tom ").json["slug"] == "claire-tom"
    for bad in ["ab", "-claire", "claire tom", "claire--tom", "été"]:
        r = share(lea.client, album["id"], slug=bad)
        assert (r.status_code, r.json["error"], r.json["field"]) == (400, "invalid_share_slug", "slug")
    other = create_album(hugo.client)
    r = share(hugo.client, other["id"], slug="claire-tom")
    assert (r.status_code, r.json["error"]) == (409, "share_slug_taken")
    assert share(lea.client, album["id"], slug="claire-tom").status_code == 200  # its own slug


def test_guest_sees_the_album_and_only_ready_photos(photographer, add_photo, shared, guest, storage):
    album, photo = shared
    album_id = uuid.UUID(album["id"])
    add_photo(photographer.id, album_id=album_id, status=PhotoStatus.processing)  # no thumbnail yet
    add_photo(photographer.id, thumb_key="t")  # camera roll, not shared

    body = guest.get("/api/public/albums/Mariage-Claire-Tom").json  # typed with capitals
    assert body["name"] == "Mariage Claire & Tom" and body["photographer"] == "Léa Dupont"
    assert body["unlocked"] and not body["protected"] and not body["live"]
    assert body["count"] == 1 and body["cover"]["id"] == str(photo.id)

    page = guest.get("/api/public/albums/mariage-claire-tom/photos").json
    assert [p["id"] for p in page["photos"]] == [str(photo.id)] and page["next_cursor"] is None
    public = page["photos"][0]
    assert public["name"] == "DSC00042.ARW" and public["format"] == "raw"
    assert {
        "camera",
        "lens",
        "iso",
        "exposure_time",
        "aperture",
        "focal_length",
        "size_bytes",
    } <= public.keys()
    assert not {"ftp_path", "album_id", "received_at", "status"} & public.keys()

    r = guest.get(f"/api/public/albums/mariage-claire-tom/photos/{photo.id}/thumb")
    assert r.status_code == 302 and "/library/u/thumbs/t.jpg?" in unquote(r.headers["Location"])
    r = guest.get(f"/api/public/albums/mariage-claire-tom/photos/{photo.id}/web?download=1")
    location = unquote(r.headers["Location"])
    assert "/library/u/web/w.jpg?" in location and 'attachment; filename="DSC00042.jpg"' in location
    # A RAW is never reachable through the share: only its derivatives.
    for route in ("file", "original"):
        assert (
            guest.get(f"/api/public/albums/mariage-claire-tom/photos/{photo.id}/{route}").status_code == 404
        )
    assert guest.get(f"/api/photos/{photo.id}/file").status_code == 401
    assert guest.get(f"/api/photos/{photo.id}/original").status_code == 401


def test_guest_pages_follow_capture_time(photographer, add_photo, guest):
    album = create_album(photographer.client)
    base = datetime(2026, 11, 17, 12, 0, tzinfo=UTC)
    photos = [
        add_photo(
            photographer.id,
            album_id=uuid.UUID(album["id"]),
            thumb_key="t",
            taken_at=base - timedelta(minutes=i),
        )
        for i in range(5)
    ]
    share(photographer.client, album["id"])
    seen, cursor = [], None
    while True:
        query = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        page = guest.get("/api/public/albums/mariage-claire-tom/photos", query_string=query).json
        seen += [p["id"] for p in page["photos"]]
        if not (cursor := page["next_cursor"]):
            break
    assert seen == [str(p.id) for p in photos]
    meta = guest.get("/api/public/albums/mariage-claire-tom").json
    assert meta["first_at"] < meta["last_at"]


def test_photos_outside_the_shared_album_are_a_404(photographer, add_photo, shared, guest):
    other = add_photo(photographer.id, thumb_key="t")
    r = guest.get(f"/api/public/albums/mariage-claire-tom/photos/{other.id}/thumb")
    assert (r.status_code, r.json["error"]) == (404, "not_found")
    assert guest.get(f"/api/public/albums/mariage-claire-tom/photos/{uuid.uuid4()}/web").status_code == 404


def test_live_album_is_flagged(photographer, guest):
    album = create_album(photographer.client, live=True)
    share(photographer.client, album["id"])
    assert guest.get("/api/public/albums/mariage-claire-tom").json["live"] is True


def test_password_locks_the_album_until_unlocked(photographer, shared, guest, app):
    album, photo = shared
    r = share(photographer.client, album["id"], password="claire2026")
    assert r.json == {"slug": "mariage-claire-tom", "protected": True}

    meta = guest.get("/api/public/albums/mariage-claire-tom").json
    assert meta == {
        "slug": "mariage-claire-tom",
        "name": "Mariage Claire & Tom",
        "photographer": "Léa Dupont",
        "protected": True,
        "unlocked": False,
    }
    for path in ["photos", f"photos/{photo.id}/thumb", f"photos/{photo.id}/web"]:
        r = guest.get(f"/api/public/albums/mariage-claire-tom/{path}")
        assert (r.status_code, r.json["error"]) == (401, "album_locked")

    r = guest.post("/api/public/albums/mariage-claire-tom/unlock", json={"password": "nope"})
    assert (r.status_code, r.json["error"], r.json["field"]) == (401, "wrong_share_password", "password")

    r = guest.post("/api/public/albums/mariage-claire-tom/unlock", json={"password": "claire2026"})
    cookie = r.headers["Set-Cookie"]
    assert r.status_code == 200 and cookie.startswith(ACCESS_COOKIE_PREFIX)
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie and "Max-Age=2592000" in cookie
    assert guest.get("/api/public/albums/mariage-claire-tom").json["unlocked"] is True
    assert guest.get(f"/api/public/albums/mariage-claire-tom/photos/{photo.id}/thumb").status_code == 302

    # Another browser still needs the password.
    assert app.test_client().get("/api/public/albums/mariage-claire-tom/photos").status_code == 401


def test_changing_the_password_locks_out_previous_guests(photographer, shared, guest):
    album, _ = shared
    share(photographer.client, album["id"], password="claire2026")
    guest.post("/api/public/albums/mariage-claire-tom/unlock", json={"password": "claire2026"})
    share(photographer.client, album["id"], password="tom-2026")
    assert guest.get("/api/public/albums/mariage-claire-tom/photos").status_code == 401
    # Changing only the address keeps the password and the guests' access.
    guest.post("/api/public/albums/mariage-claire-tom/unlock", json={"password": "tom-2026"})
    share(photographer.client, album["id"], slug="claire-et-tom")
    meta = guest.get("/api/public/albums/claire-et-tom").json
    assert meta["protected"] and meta["unlocked"]


def test_removing_the_password_opens_the_album(photographer, shared, guest):
    album, _ = shared
    share(photographer.client, album["id"], password="claire2026")
    assert share(photographer.client, album["id"], password=None).json["protected"] is False
    assert guest.get("/api/public/albums/mariage-claire-tom/photos").status_code == 200
    # Unlocking an open album is harmless.
    assert (
        guest.post("/api/public/albums/mariage-claire-tom/unlock", json={"password": "x"}).status_code == 200
    )


def test_short_password_is_refused(photographer, shared):
    album, _ = shared
    r = share(photographer.client, album["id"], password="abc")
    assert (r.status_code, r.json["error"], r.json["field"]) == (400, "share_password_too_short", "password")


def test_stopping_the_share_breaks_the_link(photographer, shared, guest):
    album, photo = shared
    assert photographer.client.delete(f"/api/me/albums/{album['id']}/share").status_code == 204
    for path in ["", "/photos", f"/photos/{photo.id}/thumb"]:
        assert guest.get(f"/api/public/albums/mariage-claire-tom{path}").status_code == 404
    r = guest.post("/api/public/albums/mariage-claire-tom/unlock", json={"password": "x"})
    assert r.status_code == 404
    assert photographer.client.get("/api/me/albums").json["albums"][0]["share"] is None


def test_suspended_photographer_links_stop_working(admin, photographer, shared, guest):
    assert admin.patch(f"/api/admin/users/{photographer.id}", json={"disabled": True}).status_code == 200
    assert guest.get("/api/public/albums/mariage-claire-tom").status_code == 404


@pytest.mark.parametrize("method", ["put", "delete"])
def test_foreign_albums_cannot_be_shared(make_photographer, method):
    owner, intruder = make_photographer("Léa"), make_photographer("Hugo")
    album = create_album(owner.client)
    r = getattr(intruder.client, method)(f"/api/me/albums/{album['id']}/share", json={})
    assert (r.status_code, r.json["error"]) == (404, "not_found")


def test_sharing_requires_a_session(app, photographer):
    album = create_album(photographer.client)
    assert share(app.test_client(), album["id"]).status_code == 401


def test_unknown_slug_is_a_404(guest):
    assert guest.get("/api/public/albums/nothing-here").status_code == 404
    r = guest.post("/api/public/albums/nothing-here/unlock", json={"password": "x"})
    assert r.status_code == 404


def test_guest_gets_the_original_of_a_jpeg(photographer, add_photo, shared, guest):
    album, _ = shared
    jpeg = add_photo(
        photographer.id,
        album_id=uuid.UUID(album["id"]),
        thumb_key="library/u/thumbs/j.jpg",
        original_name="DSC00043.JPG",
        format=PhotoFormat.jpeg,
    )
    base = f"/api/public/albums/mariage-claire-tom/photos/{jpeg.id}"
    r = guest.get(f"{base}/file?download=1")
    assert r.status_code == 302 and 'attachment; filename="DSC00043.JPG"' in unquote(r.headers["Location"])
    r = guest.get(f"{base}/original")
    assert r.status_code == 200 and r.data.startswith(b"\xff\xd8")
