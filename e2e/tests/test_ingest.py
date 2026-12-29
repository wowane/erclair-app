"""Camera -> FTP (SFTPGo) -> ingest area -> worker -> Postgres and S3 -> API: the product's core promise."""

import ftplib

import pytest
import requests
from botocore.exceptions import ClientError
from stack import CAMERA_FOLDER, FTP_HOST, FTP_PORT, fake_raw, unique_jpeg, wait_for


def fetch_image(api, photo_id: str, kind: str) -> bytes:
    """Follow the API's 302 to the signed S3 URL, like an <img> tag does."""
    r = api.get(f"/photos/{photo_id}/{kind}", allow_redirects=False)
    assert r.status_code == 302, r.text
    image = requests.get(r.headers["Location"], timeout=15)
    assert image.status_code == 200 and image.headers["Content-Type"] == "image/jpeg"
    return image.content


def test_jpeg_and_raw_from_the_camera_reach_the_gallery(photographer):
    jpeg, raw = unique_jpeg(), fake_raw("sony")
    photographer.camera.upload({"DSC00001.JPG": jpeg, "DSC00002.ARW": raw})

    photos = {p["name"]: p for p in photographer.wait_for_photos(2)}
    assert set(photos) == {"DSC00001.JPG", "DSC00002.ARW"}
    for photo in photos.values():
        assert photo["status"] == "ready" and photo["has_thumb"] and photo["blurhash"]
        assert photo["ftp_path"] == f"/{CAMERA_FOLDER}/{photo['name']}"
        assert photo["album_id"] is None  # no live album: camera roll
    assert photos["DSC00001.JPG"]["format"] == "jpeg" and photos["DSC00001.JPG"]["size_bytes"] == len(jpeg)
    raw_photo = photos["DSC00002.ARW"]
    assert raw_photo["format"] == "raw" and raw_photo["size_bytes"] == len(raw)
    assert raw_photo["camera"] == "Sony ILCE-7M4" and raw_photo["lens"] == "FE 24-70mm F2.8 GM II"
    exposure = [raw_photo[k] for k in ("focal_length", "aperture", "exposure_time", "iso")]
    assert exposure == [35.0, 2.8, 0.004, 800]

    # Derivatives carry no metadata (no GPS leak); the original is the camera's file, byte for byte.
    for photo in photos.values():
        assert b"Exif\x00\x00" not in fetch_image(photographer.api, photo["id"], "thumb")
    original = photographer.api.get(f"/photos/{raw_photo['id']}/file?download=1", allow_redirects=False)
    download = requests.get(original.headers["Location"], timeout=15)
    assert download.content == raw
    assert 'attachment; filename="DSC00002.ARW"' in download.headers["Content-Disposition"]

    space = photographer.api.json_call("GET", "/me/space")
    assert space["photos"]["count"] == 2 and space["pending"] == []
    assert space["ftp"]["protocol"] == "ftp"  # read from SFTPGo's status: Compose runs plain FTP


def test_the_same_shot_sent_twice_is_one_photo(photographer):
    jpeg = unique_jpeg()
    photographer.camera.upload({"DSC00001.JPG": jpeg})
    photographer.wait_for_photos(1)
    photographer.camera.upload({"DSC00001-retry.JPG": jpeg})
    wait_for(
        lambda: not photographer.api.json_call("GET", "/me/space")["pending"], "the retry to be consumed"
    )
    assert len(photographer.roll()) == 1


def test_a_fake_photo_is_quarantined_not_shown(photographer, ingest_area):
    photographer.camera.upload({"DSC00009.JPG": b"GIF89a" + b"\x00" * 1000})
    path = f"/quarantine/invalid/{photographer.ftp_username}/{CAMERA_FOLDER}/DSC00009.JPG"

    try:
        wait_for(lambda: ingest_area.exists(path), "the fake JPEG to be quarantined")
        assert photographer.api.json_call("GET", "/me/space")["pending"] == []
        assert photographer.roll() == []
    finally:
        ingest_area.delete(path)  # deleting the user does not touch quarantine/


def test_a_file_still_being_sent_is_neither_listed_nor_imported(photographer):
    """Atomic uploads (`SFTPGO_COMMON__UPLOAD_MODE=1`): half a photo never reaches the worker."""
    jpeg = unique_jpeg(1)
    with photographer.camera.connect() as ftp:
        ftp.voidcmd("TYPE I")
        data = ftp.transfercmd("STOR DSC00001.JPG")
        data.sendall(jpeg[: len(jpeg) // 2])
        # Another file sent meanwhile goes all the way through: the worker has looked at the area since.
        photographer.camera.upload({"DSC00002.JPG": unique_jpeg(2)})
        (photo,) = photographer.wait_for_photos(1)
        assert photo["name"] == "DSC00002.JPG"
        assert photographer.api.json_call("GET", "/me/space")["pending"] == []
        data.sendall(jpeg[len(jpeg) // 2 :])
        data.close()
        ftp.voidresp()
    photos = {p["name"]: p for p in photographer.wait_for_photos(2)}
    assert photos["DSC00001.JPG"]["size_bytes"] == len(jpeg) and photos["DSC00001.JPG"]["status"] == "ready"


def test_the_live_album_collects_new_photos(photographer):
    album = photographer.api.json_call(
        "POST", "/me/albums", {"name": "Mariage Claire", "live": True}, expect=201
    )
    photographer.camera.upload({"DSC00001.JPG": unique_jpeg()})

    (photo,) = photographer.wait_for_photos(1, album=album["id"])
    assert photo["album_id"] == album["id"]
    assert photographer.roll() == []

    photographer.api.json_call("PUT", "/me/live-album", {"album_id": None})
    photographer.camera.upload({"DSC00002.JPG": unique_jpeg(1)})
    (later,) = photographer.wait_for_photos(1)
    assert later["album_id"] is None


def test_the_import_log_traces_every_file(photographer, ingest_area):
    jpeg = unique_jpeg()
    photographer.camera.upload(
        {"DSC00001.JPG": jpeg, "DSC00001-retry.JPG": jpeg, "IMG_0001.HEIC": b"\x00" * 64}
    )
    path = f"/quarantine/invalid/{photographer.ftp_username}/{CAMERA_FOLDER}/IMG_0001.HEIC"
    try:

        def logged():
            imports = photographer.api.json_call("GET", "/me/imports")["imports"]
            return imports if imports and imports[0]["counts"]["total"] == 3 else None

        (imp,) = wait_for(logged, "the three uploads to be logged")
        assert imp["live"] and imp["in_roll"]
        assert {k: imp["counts"][k] for k in ("stored", "duplicate", "rejected")} == {
            "stored": 1,
            "duplicate": 1,
            "rejected": 1,
        }
        files = photographer.api.json_call("GET", f"/me/imports/{imp['id']}/files")["files"]
        by_name = {f["name"]: f for f in files}
        assert by_name["IMG_0001.HEIC"]["reason"] == "unsupported"
        assert by_name["DSC00001-retry.JPG"]["photo"]["id"] == by_name["DSC00001.JPG"]["photo"]["id"]
        assert by_name["DSC00001.JPG"]["ftp_path"] == f"/{CAMERA_FOLDER}/DSC00001.JPG"
    finally:
        ingest_area.delete(path)


def test_the_service_account_and_the_cameras_have_their_own_doors(
    photographer, sftpgo_url, service_credentials
):
    """The account that sees every upload never signs in on the camera port; a camera never signs in over HTTP."""
    with ftplib.FTP() as ftp:
        ftp.connect(FTP_HOST, FTP_PORT, timeout=15)
        with pytest.raises(ftplib.error_perm, match="530"):
            ftp.login(service_credentials.login, service_credentials.password)
    camera = (photographer.ftp_username, photographer.ftp_password)
    assert requests.get(f"{sftpgo_url}/api/v2/user/token", auth=camera, timeout=15).status_code == 403


def test_stored_photos_leave_the_ingest_area_for_the_library(photographer, s3, ingest_area, library_bucket):
    photographer.camera.upload({"DSC00010.JPG": unique_jpeg(10)})
    photographer.wait_for_photos(1)
    stored = s3.list_objects_v2(Bucket=library_bucket, Prefix=f"library/{photographer.id}/").get(
        "Contents", []
    )
    assert {o["Key"].split("/")[2] for o in stored} >= {"originals", "thumbs"}
    assert ingest_area.names(f"/processing/{photographer.ftp_username}") == []
    assert ingest_area.names(f"/ingest/{photographer.ftp_username}/{CAMERA_FOLDER}") == []


def test_the_apps_cannot_create_buckets(s3, library_bucket):
    """Buckets belong to the infrastructure."""
    with pytest.raises(ClientError) as error:
        s3.create_bucket(Bucket=f"{library_bucket}-planted")
    assert error.value.response["Error"]["Code"] == "AccessDenied"
