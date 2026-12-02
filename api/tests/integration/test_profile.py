"""The photographer's name and public profile, and what a guest of a shared album sees of it."""

import base64

import pytest
from fakes import tiny_jpeg

PROFILE = {
    "name": "Inès Moreau",
    "bio": "Weddings and portraits.",
    "links": [
        {"kind": "phone", "value": "+33 6 12 34 56 78"},
        {"kind": "website", "value": "atelier-moreau.fr"},
        {"kind": "instagram", "value": "@Atelier.Moreau"},
    ],
}


@pytest.fixture
def guest(app):
    """A browser with no session at all."""
    return app.test_client()


def create_album(client) -> dict:
    return client.post("/api/me/albums", json={"name": "Mariage Claire & Tom"}).json


def share(client, album_id, **body):
    return client.put(f"/api/me/albums/{album_id}/share", json=body)


def save(client, **changes):
    return client.put("/api/me/profile", json={**PROFILE, **changes})


def test_a_photographer_edits_their_name_and_profile(photographer):
    r = save(photographer.client)
    assert r.status_code == 200, r.json
    user = r.json["user"]
    assert user["name"] == "Inès Moreau"
    assert user["links"] == [
        {"kind": "phone", "value": "+33 6 12 34 56 78"},
        {"kind": "website", "value": "https://atelier-moreau.fr"},
        {"kind": "instagram", "value": "atelier.moreau"},
    ]
    assert photographer.client.get("/api/auth/me").json["user"]["bio"] == "Weddings and portraits."


def test_the_login_and_ftp_username_never_change(photographer):
    r = save(photographer.client, login="someone-else", ftp_username="someone-else")
    assert r.status_code == 200
    assert (r.json["user"]["login"], r.json["user"]["ftp_username"]) == (
        photographer.login,
        photographer.ftp_username,
    )


def test_empty_fields_are_removed(photographer):
    save(photographer.client)
    user = save(photographer.client, bio="", links=[{"kind": "website", "value": " "}]).json["user"]
    assert (user["bio"], user["links"]) == (None, [])


@pytest.mark.parametrize(
    "field, value",
    [
        ("name", "I"),
        ("links", [{"kind": "phone", "value": "call me"}]),
        ("links", [{"kind": "website", "value": "javascript:alert(1)"}]),
        ("links", [{"kind": "instagram", "value": "https://evil.example/x"}]),
        ("links", [{"kind": "myspace", "value": "tom"}]),
        ("bio", "x" * 301),
    ],
)
def test_invalid_values_name_their_field(photographer, field, value):
    r = save(photographer.client, **{field: value})
    assert (r.status_code, r.json["error"], r.json["field"]) == (400, "invalid_input", field)


def test_the_admin_has_no_public_profile(admin):
    assert save(admin).status_code == 403


def test_writes_need_json_and_a_session(photographer, guest):
    assert guest.put("/api/me/profile", json=PROFILE).status_code == 401
    assert photographer.client.put("/api/me/profile", data="name=x").status_code == 415


def test_guests_see_the_profile_of_an_unlocked_album(photographer, guest, storage):
    save(photographer.client)
    photographer.client.put("/api/me/avatar", json={"image": base64.b64encode(tiny_jpeg()).decode()})
    album = create_album(photographer.client)
    share(photographer.client, album["id"])
    body = guest.get("/api/public/albums/mariage-claire-tom").json
    profile = body["profile"]
    assert (
        profile["name"] == "Inès Moreau"
        and {"kind": "instagram", "value": "atelier.moreau"} in profile["links"]
    )
    assert profile["avatar_url"].startswith(storage.PUBLIC)
    assert "email" not in profile and photographer.email not in str(body)  # the account e-mail stays private


def test_no_profile_without_anything_to_show(photographer, guest):
    album = create_album(photographer.client)
    share(photographer.client, album["id"])
    assert guest.get("/api/public/albums/mariage-claire-tom").json["profile"] is None


def test_a_locked_album_keeps_the_profile_back(photographer, guest):
    save(photographer.client)
    album = create_album(photographer.client)
    share(photographer.client, album["id"], password="claire2026")
    body = guest.get("/api/public/albums/mariage-claire-tom").json
    assert "profile" not in body


def test_a_suspended_photographers_album_is_gone_too(photographer, admin, guest):
    save(photographer.client)
    album = create_album(photographer.client)
    share(photographer.client, album["id"])
    admin.patch(f"/api/admin/users/{photographer.id}", json={"disabled": True})
    assert guest.get("/api/public/albums/mariage-claire-tom").status_code == 404


def test_an_email_link_is_shown_only_because_the_photographer_typed_it(photographer, guest):
    album = create_album(photographer.client)
    share(photographer.client, album["id"])
    save(photographer.client, links=[{"kind": "email", "value": "bookings@atelier-moreau.fr"}])
    links = guest.get("/api/public/albums/mariage-claire-tom").json["profile"]["links"]
    assert links == [{"kind": "email", "value": "bookings@atelier-moreau.fr"}]
