"""The photographer's own space: FTP settings, pending uploads, recent photos, import preset."""

from datetime import UTC, datetime, timedelta

from erclair_api.library.space import RECENT_PHOTOS_LIMIT


def test_space_view(photographer, add_photo, ingest_area):
    ingest_area.files.update(
        {f"{photographer.ftp_username}/DCIM/100MSDCF/DSC1.JPG": 1234, "someone-else/DSC9.JPG": 99}
    )
    base = datetime(2026, 11, 17, 10, 0, tzinfo=UTC)
    for i in range(RECENT_PHOTOS_LIMIT + 2):
        add_photo(photographer.id, size_bytes=100, received_at=base + timedelta(minutes=i))

    space = photographer.client.get("/api/me/space").json
    assert space["user"]["login"] == photographer.login
    assert space["ftp"] == {
        "host": "ftp.example.test",
        "port": 2121,
        "username": photographer.ftp_username,
        "directory": "/",
        "mode": "passive",
        "protocol": "ftp",
        "allowed_formats": ["JPEG", "RAW"],
        "exists": True,
        "enabled": True,
        "last_login": None,
        "used_bytes": 0,
        "used_files": 0,
    }
    assert space["pending"] == [
        {"path": "DCIM/100MSDCF/DSC1.JPG", "size_bytes": 1234, "uploaded_at": "2026-11-17T10:00:00+00:00"}
    ]
    photos = space["photos"]
    assert photos["count"] == RECENT_PHOTOS_LIMIT + 2 and photos["bytes"] == 100 * (RECENT_PHOTOS_LIMIT + 2)
    assert len(photos["recent"]) == RECENT_PHOTOS_LIMIT
    assert space["import"]["preset"] == "original" and space["live_album"] is None


def test_space_serializes_photo_metadata(photographer, add_photo):
    add_photo(
        photographer.id,
        camera_make="SONY",
        camera_model="ILCE-7M4",
        lens="FE 24-70mm F2.8 GM II",
        focal_length=35.0,
        aperture=2.8,
        exposure_time=0.004,
        iso=800,
        taken_at=datetime(2026, 6, 20, 22, 30, tzinfo=UTC),
        width=4672,
        height=7008,
        blurhash="LKO2?U%2Tw=w]~RBVZRi};RPxuwH",
        thumb_key="library/x/thumbs/aa/aa.jpg",
    )
    (photo,) = photographer.client.get("/api/me/space").json["photos"]["recent"]
    assert photo["camera"] == "Sony ILCE-7M4" and photo["lens"] == "FE 24-70mm F2.8 GM II"
    assert [photo[k] for k in ("focal_length", "aperture", "exposure_time", "iso")] == [35.0, 2.8, 0.004, 800]
    assert photo["taken_at"] == photo["sort_at"] == "2026-06-20T22:30:00+00:00"
    assert (photo["width"], photo["height"], photo["status"]) == (4672, 7008, "ready")
    assert photo["has_thumb"] and not photo["has_web"]
    assert "s3_key" not in photo and "sha256" not in photo  # storage layout stays private


def test_rotate_own_ftp_password(photographer, sftpgo):
    r = photographer.client.post("/api/me/ftp-password")
    assert r.status_code == 200
    assert sftpgo.users[photographer.ftp_username]["password"] == r.json["ftp_password"]


def test_admin_has_no_ftp_account(admin):
    r = admin.post("/api/me/ftp-password")
    assert (r.status_code, r.json["error"]) == (400, "no_ftp_account")


def test_choose_import_preset(photographer):
    r = photographer.client.put("/api/me/import", json={"preset": "high"})
    assert r.status_code == 200
    assert (r.json["preset"], r.json["max_px"], r.json["max_bytes"]) == ("high", 3840, 4 * 1024 * 1024)
    r = photographer.client.put("/api/me/import", json={"preset": "huge"})
    assert (r.status_code, r.json["error"], r.json["field"]) == (400, "invalid_input", "preset")
    assert photographer.client.get("/api/me/space").json["import"]["preset"] == "high"
