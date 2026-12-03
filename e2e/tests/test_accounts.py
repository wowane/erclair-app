"""Account lifecycle across the app and the real FTP server."""

import ftplib

import pytest
from stack import Api, Camera, unique_jpeg


def test_each_camera_only_sees_its_own_space(make_photographer):
    lea, hugo = make_photographer("Léa"), make_photographer("Hugo")
    lea.camera.upload({"DSC00001.JPG": unique_jpeg()})
    (photo,) = lea.wait_for_photos(1)

    with hugo.camera.connect() as ftp:
        assert ftp.pwd() == "/"
        assert "DCIM" not in ftp.nlst()  # Léa's folders are not visible
        with pytest.raises(ftplib.error_perm):
            ftp.cwd(f"../{lea.ftp_username}")
        ftp.cwd("..")  # the chroot keeps it at its own root
        assert ftp.pwd() == "/"

    for kind in ("file", "thumb", "web"):
        r = hugo.api.get(f"/photos/{photo['id']}/{kind}", allow_redirects=False)
        assert r.status_code == 404, kind
    assert hugo.roll() == []


def test_suspended_account_cannot_upload_nor_sign_in(admin, photographer):
    admin.json_call("PATCH", f"/admin/users/{photographer.id}", {"disabled": True})
    assert not photographer.camera.can_log_in()
    assert photographer.api.get("/auth/me").status_code == 401  # open sessions are revoked
    r = Api().post("/auth/login", json={"login": photographer.login, "password": photographer.web_password})
    assert (r.status_code, r.json()["error"]) == (403, "disabled")

    admin.json_call("PATCH", f"/admin/users/{photographer.id}", {"disabled": False})
    assert photographer.camera.can_log_in()
    Api.login(photographer.credentials)


def test_rotated_ftp_password_replaces_the_old_one(admin, photographer):
    new = admin.json_call("POST", f"/admin/users/{photographer.id}/ftp-password")["ftp_password"]
    assert not photographer.camera.can_log_in()
    Camera(photographer.ftp_username, new).upload({"DSC00001.JPG": unique_jpeg()})
    photographer.wait_for_photos(1)


def test_deleted_account_loses_ftp_and_photos(admin, photographer):
    photographer.camera.upload({"DSC00001.JPG": unique_jpeg()})
    (photo,) = photographer.wait_for_photos(1)

    admin.json_call("DELETE", f"/admin/users/{photographer.id}")
    assert not photographer.camera.can_log_in()
    assert admin.get(f"/photos/{photo['id']}/file", allow_redirects=False).status_code == 404
    assert photographer.api.get("/auth/me").status_code == 401


def test_photographers_cannot_use_admin_routes(photographer):
    for method, path in [("GET", "/admin/users"), ("POST", f"/admin/users/{photographer.id}/ftp-password")]:
        r = photographer.api.request(method, path, json={})
        assert (r.status_code, r.json()["error"]) == (403, "forbidden"), path
