"""Profile photo: upload, replace, remove, and what leaves with the account."""

import base64

import pytest
from fakes import tiny_jpeg


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def put(client, data: bytes):
    return client.put("/api/me/avatar", json={"image": b64(data)})


def test_a_new_account_has_no_photo(photographer):
    assert photographer.client.get("/api/auth/me").json["user"]["avatar_url"] is None


def test_upload_stores_the_jpeg_and_exposes_a_signed_url(photographer, storage):
    r = put(photographer.client, tiny_jpeg())
    assert r.status_code == 200
    url = r.json["user"]["avatar_url"]
    assert url.startswith(f"{storage.PUBLIC}/library/{photographer.id}/avatar/") and ".jpg?" in url
    assert [k for k in storage.objects if "/avatar/" in k]
    # The photo follows the account everywhere the user is serialized.
    assert photographer.client.get("/api/auth/me").json["user"]["avatar_url"]


def test_replacing_the_photo_deletes_the_previous_one(photographer, storage):
    put(photographer.client, tiny_jpeg(256, 256))
    (first,) = [k for k in storage.objects if "/avatar/" in k]
    assert put(photographer.client, tiny_jpeg(300, 300)).status_code == 200
    keys = [k for k in storage.objects if "/avatar/" in k]
    assert len(keys) == 1 and keys != [first] and first in storage.deleted_keys


def test_uploading_the_same_photo_twice_keeps_it(photographer, storage):
    put(photographer.client, tiny_jpeg())
    assert put(photographer.client, tiny_jpeg()).status_code == 200
    assert len([k for k in storage.objects if "/avatar/" in k]) == 1 and not storage.deleted_keys


def test_remove_deletes_the_object_and_falls_back_to_initials(photographer, storage):
    put(photographer.client, tiny_jpeg())
    r = photographer.client.delete("/api/me/avatar")
    assert r.status_code == 200 and r.json["user"]["avatar_url"] is None
    assert not [k for k in storage.objects if "/avatar/" in k]
    assert photographer.client.delete("/api/me/avatar").status_code == 200  # idempotent


@pytest.mark.parametrize(
    "data",
    [b"GIF89a" + b"\x00" * 40, tiny_jpeg(2000, 2000), tiny_jpeg() + b"\x00" * (600 * 1024), b""],
    ids=["not-a-jpeg", "too-many-pixels", "too-heavy", "empty"],
)
def test_rejects_unusable_images(photographer, storage, data):
    r = put(photographer.client, data)
    assert r.status_code == 400 and r.json["error"] in {"invalid_avatar", "invalid_input"}
    assert not storage.objects


def test_rejects_invalid_base64(photographer):
    r = photographer.client.put("/api/me/avatar", json={"image": "not base64!!"})
    assert r.status_code == 400 and r.json["error"] == "invalid_avatar"


def test_requires_a_session_and_json(app, photographer):
    assert app.test_client().put("/api/me/avatar", json={"image": "AA=="}).status_code == 401
    r = photographer.client.put("/api/me/avatar", data="image=AA==", content_type="text/plain")
    assert r.status_code == 415


def test_deleting_the_account_removes_the_photo(admin, photographer, storage):
    put(photographer.client, tiny_jpeg())
    assert admin.delete(f"/api/admin/users/{photographer.id}").status_code in (200, 204)
    assert not [k for k in storage.objects if "/avatar/" in k]
    assert f"library/{photographer.id}/" in storage.deleted_prefixes
