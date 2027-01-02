"""Expiry: what a scheduled job deletes, down to the files in S3, and what the camera can send again afterwards.

The instance of `make e2e` keeps photos 7 days. Nothing else in the suite is that old, and the archives
of other tests are too fresh to go: safe next to them."""

import requests
from stack import WEB_URL, unique_jpeg, wait_for


def purge(token: str) -> None:
    """What the scheduled job does: call again until nothing is left."""
    while True:
        r = requests.delete(
            f"{WEB_URL}/api/library/expired", headers={"Authorization": f"Bearer {token}"}, timeout=30
        )
        assert r.status_code == 200 and r.json()["refused"] == 0, r.text
        if not r.json()["remaining"]:
            return


def test_expired_photos_go_for_good_and_can_be_sent_again(
    photographer, expired_token, age, s3, library_bucket
):
    api, camera = photographer.api, photographer.camera

    def objects() -> set[str]:
        listed = s3.list_objects_v2(Bucket=library_bucket, Prefix=f"library/{photographer.id}/")
        return {o["Key"] for o in listed.get("Contents", [])}

    def original(photo: dict) -> bytes:
        r = api.get(f"/photos/{photo['id']}/file?download=1", allow_redirects=False)
        download = requests.get(r.headers["Location"], timeout=15)
        assert download.status_code == 200
        return download.content

    old, recent = unique_jpeg(0), unique_jpeg(1)
    camera.upload({"DSC00001.JPG": old})
    [first] = photographer.wait_for_photos(1)
    album = api.json_call("POST", "/me/albums", {"name": "Gala", "live": False}, expect=201)
    api.json_call("POST", f"/me/albums/{album['id']}/photos/add", {"ids": [first["id"]]})
    archives = f"/me/albums/{album['id']}/archives"
    api.json_call("POST", f"{archives}/jpeg", {}, expect=202)
    wait_for(lambda: api.json_call("GET", archives)["archives"][0]["state"] == "ready", "the album's .zip")
    age(photographer.id, days=8)
    expired = objects()
    camera.upload({"DSC00002.JPG": recent})
    [second] = photographer.wait_for_photos(1)
    assert len(expired) == 4 and len(objects()) == 7  # original, thumbnail and web size of each, and the .zip

    wrong = {"Authorization": "Bearer wrong"}
    assert requests.delete(f"{WEB_URL}/api/library/expired", headers=wrong, timeout=15).status_code == 401
    assert len(objects()) == 7
    purge(expired_token)
    assert len(objects()) == 3 and not objects() & expired
    assert api.json_call("GET", "/me/albums")["albums"] == []
    assert [p["id"] for p in photographer.roll()] == [second["id"]]
    assert original(second) == recent

    camera.upload({"DSC00001.JPG": old})
    photos = {p["id"]: p for p in photographer.wait_for_photos(2)}
    del photos[second["id"]]
    [back] = photos.values()
    assert back["id"] != first["id"] and original(back) == old
    purge(expired_token)  # it counts from its new arrival
    assert len(photographer.roll()) == 2
