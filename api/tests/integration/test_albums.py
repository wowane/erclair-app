"""Albums, the live album and the camera roll ("Pellicule": photos outside any album)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from erclair_api.library.albums import PAGE_MAX


def create_album(client, name="Mariage Claire", live=False) -> dict:
    r = client.post("/api/me/albums", json={"name": name, "live": live})
    assert r.status_code == 201, r.json
    return r.json


def test_new_photographer_only_has_an_empty_roll(photographer):
    body = photographer.client.get("/api/me/albums").json
    assert body == {
        "live_album_id": None,
        "roll": {"id": "roll", "name": None, "count": 0, "last_at": None, "cover": None},
        "albums": [],
    }


def test_create_live_album_then_switch_and_stop(photographer):
    client = photographer.client
    first = create_album(client, "  Mariage Claire ", live=True)
    assert first["name"] == "Mariage Claire" and first["live"] is True and first["count"] == 0
    assert client.get("/api/me/space").json["live_album"] == {"id": first["id"], "name": "Mariage Claire"}

    second = create_album(client, "Gala", live=True)  # only one live album at a time
    albums = {a["name"]: a for a in client.get("/api/me/albums").json["albums"]}
    assert albums["Gala"]["live"] and not albums["Mariage Claire"]["live"]

    plain = create_album(client, "Archives")
    assert plain["live"] is False
    assert client.get("/api/me/albums").json["live_album_id"] == second["id"]

    assert client.put("/api/me/live-album", json={"album_id": first["id"]}).json == {
        "live_album_id": first["id"]
    }
    assert client.put("/api/me/live-album", json={"album_id": None}).json == {"live_album_id": None}
    assert client.get("/api/me/space").json["live_album"] is None


def test_album_summaries_count_photos_and_pick_the_newest_as_cover(photographer, add_photo):
    album = create_album(photographer.client)
    album_id = uuid.UUID(album["id"])
    add_photo(photographer.id, album_id=album_id)
    newest = add_photo(photographer.id, album_id=album_id)
    add_photo(photographer.id)  # roll

    body = photographer.client.get("/api/me/albums").json
    (summary,) = body["albums"]
    assert summary["count"] == 2 and summary["cover"]["id"] == str(newest.id)
    assert body["roll"]["count"] == 1


def test_rename_validates_the_name(photographer):
    album = create_album(photographer.client)
    r = photographer.client.patch(f"/api/me/albums/{album['id']}", json={"name": "  Gala 2026 "})
    assert r.json == {"id": album["id"], "name": "Gala 2026"}
    r = photographer.client.patch(f"/api/me/albums/{album['id']}", json={"name": " a "})
    assert (r.status_code, r.json["field"]) == (400, "name")


def test_deleting_an_album_keeps_its_photos_in_the_roll(photographer, add_photo):
    client = photographer.client
    album = create_album(client, live=True)
    add_photo(photographer.id, album_id=uuid.UUID(album["id"]))

    assert client.delete(f"/api/me/albums/{album['id']}").status_code == 204
    body = client.get("/api/me/albums").json
    assert body["albums"] == [] and body["live_album_id"] is None  # FK ON DELETE SET NULL
    assert body["roll"]["count"] == 1
    assert client.get(f"/api/me/albums/{album['id']}").status_code == 404


@pytest.mark.parametrize(
    "method, path, body",
    [
        ("get", "/api/me/albums/{id}", None),
        ("patch", "/api/me/albums/{id}", {"name": "Mine now"}),
        ("delete", "/api/me/albums/{id}", None),
        ("put", "/api/me/live-album", {"album_id": "{id}"}),
    ],
)
def test_foreign_albums_are_invisible(make_photographer, method, path, body):
    owner, intruder = make_photographer("Léa"), make_photographer("Hugo")
    album = create_album(owner.client)
    if body:
        body = {k: v.format(id=album["id"]) if isinstance(v, str) else v for k, v in body.items()}
    r = getattr(intruder.client, method)(path.format(id=album["id"]), json=body)
    assert (r.status_code, r.json["error"]) == (404, "not_found")
    assert owner.client.get(f"/api/me/albums/{album['id']}").json["album"]["name"] == "Mariage Claire"


def test_foreign_photos_never_show_in_my_roll(make_photographer, add_photo):
    lea, hugo = make_photographer("Léa"), make_photographer("Hugo")
    add_photo(lea.id)
    assert hugo.client.get("/api/me/albums/roll").json["photos"] == []


@pytest.mark.parametrize("ref", ["not-a-uuid", str(uuid.uuid4())])
def test_unknown_album_is_a_404(photographer, ref):
    assert photographer.client.get(f"/api/me/albums/{ref}").status_code == 404


def test_gallery_pages_follow_capture_time_and_are_stable(photographer, add_photo):
    """Order: capture time (else reception time) desc, id desc on ties; new arrivals do not shift pages."""
    base = datetime(2026, 11, 17, 12, 0, tzinfo=UTC)
    photos = [
        add_photo(photographer.id, taken_at=base - timedelta(hours=3)),
        add_photo(photographer.id, taken_at=base - timedelta(hours=1)),
        add_photo(photographer.id, taken_at=None, received_at=base - timedelta(hours=2)),  # no EXIF date
        add_photo(photographer.id, taken_at=base),
        add_photo(photographer.id, taken_at=base),  # same instant: burst shooting
        add_photo(photographer.id, taken_at=base - timedelta(days=1)),
    ]
    expected = [str(p.id) for p in sorted(photos, key=lambda p: (p.sort_at, p.id), reverse=True)]

    seen, cursor, pages = [], None, 0
    while True:
        query = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        page = photographer.client.get("/api/me/albums/roll", query_string=query).json
        seen += [p["id"] for p in page["photos"]]
        pages += 1
        if pages == 1:
            # A photo arriving while browsing lands on top, not in the middle of the next page.
            add_photo(photographer.id, taken_at=base + timedelta(hours=1))
        cursor = page["next_cursor"]
        if cursor is None:
            break
    assert seen == expected and pages == 3
    assert page["album"]["count"] == 7


def test_page_limit_is_clamped(photographer, add_photo):
    for _ in range(3):
        add_photo(photographer.id)
    zero = photographer.client.get("/api/me/albums/roll?limit=0").json
    assert len(zero["photos"]) == 1 and zero["next_cursor"]
    assert len(photographer.client.get(f"/api/me/albums/roll?limit={PAGE_MAX + 1}").json["photos"]) == 3


def test_invalid_cursor_is_a_400(photographer):
    r = photographer.client.get("/api/me/albums/roll?cursor=garbage")
    assert (r.status_code, r.json["error"]) == (400, "invalid_cursor")
