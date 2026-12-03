"""Admin: photographer lifecycle, kept in sync between the app DB and SFTPGo."""

import re
import uuid

import pytest
from sqlalchemy import func, select

from erclair_api.accounts import users
from erclair_api.db import session_scope
from erclair_api.db.models import Photo, User

ADMIN_ROUTES = [
    ("get", "/api/admin/users"),
    ("post", "/api/admin/users"),
    ("get", "/api/admin/users/{id}"),
    ("get", "/api/admin/users/{id}/profile"),
    ("patch", "/api/admin/users/{id}"),
    ("put", "/api/admin/users/{id}/import"),
    ("post", "/api/admin/users/{id}/ftp-password"),
    ("post", "/api/admin/users/{id}/web-password"),
    ("delete", "/api/admin/users/{id}"),
]


@pytest.mark.parametrize("method, path", ADMIN_ROUTES)
def test_admin_routes_are_closed_to_photographers_and_strangers(app, photographer, method, path):
    url = path.format(id=photographer.id)
    as_photographer = getattr(photographer.client, method)(url, json={})
    assert (as_photographer.status_code, as_photographer.json["error"]) == (403, "forbidden")
    anonymous = getattr(app.test_client(), method)(url, json={})
    assert anonymous.status_code == 401


def test_create_photographer(admin, sftpgo, login):
    r = admin.post(
        "/api/admin/users",
        json={
            "name": "  Léa Dupont ",
            "login": " Lea ",
            "email": "Lea@Example.FR",
        },
    )
    assert r.status_code == 201
    user, creds = r.json["user"], r.json["credentials"]
    assert (user["login"], user["email"]) == ("lea", "lea@example.fr") and user["name"] == "Léa Dupont"
    assert user["ftp_username"] == "lea" and user["role"] == "photographer" and not user["disabled"]

    # SFTPGo account: same password, chrooted to its ingest prefix, FTP only.
    ftp = sftpgo.users["lea"]
    assert ftp["password"] == creds["ftp_password"]
    assert ftp["additional_info"] == f"erclair:user:{user['id']}"
    assert ftp["home_dir"] == "/srv/sftpgo/erclair/ingest/lea"
    assert set(ftp["filters"]["denied_protocols"]) == {"SSH", "HTTP", "DAV"}
    assert re.fullmatch(r"[a-z2-9]{16}", creds["ftp_password"])
    assert creds["ftp_password"] != creds["web_password"]

    login("lea", creds["web_password"])  # the one-time web password works


def test_login_is_the_ftp_username(admin, sftpgo):
    r = admin.post("/api/admin/users", json={"name": "Hugo Martin", "login": "hugo"})
    assert r.status_code == 201
    assert r.json["user"]["login"] == r.json["user"]["ftp_username"] == "hugo"
    assert "hugo" in sftpgo.users


@pytest.mark.parametrize(
    "body, status, code, field",
    [
        ({"name": "Léa", "login": "lea", "email": "not-an-email"}, 400, "invalid_input", "email"),
        ({"name": "L", "login": "lea"}, 400, "invalid_input", "name"),
        ({"name": "Léa", "login": "PHOTO1"}, 409, "login_taken", "login"),
        ({"name": "Léa", "login": "lea", "email": "P1@ERCLAIR.TEST"}, 409, "email_taken", "email"),
        ({"name": "Léa", "login": "a b"}, 400, "invalid_login", "login"),
        ({"name": "Léa", "login": "ab"}, 400, "invalid_login", "login"),
        ({"name": "Léa", "login": "lea@x.fr"}, 400, "invalid_login", "login"),
    ],
)
def test_create_photographer_rejects(admin, make_photographer, sftpgo, body, status, code, field):
    make_photographer()  # photo1 / p1@erclair.test
    r = admin.post("/api/admin/users", json=body)
    assert (r.status_code, r.json["error"], r.json.get("field")) == (status, code, field)
    assert len(sftpgo.users) == 1  # nothing half-created


def test_login_taken_in_sftpgo_only(admin, sftpgo):
    """An orphan SFTPGo account (created by hand) must not be hijacked."""
    sftpgo.create_user("orphan", "x", "manual")
    r = admin.post("/api/admin/users", json={"name": "Léa", "login": "orphan"})
    assert (r.status_code, r.json["error"]) == (409, "login_taken")
    assert sftpgo.users["orphan"]["password"] == "x"


def test_failed_db_write_removes_the_ftp_account(admin, sftpgo, monkeypatch):
    def broken_hash(_password):
        raise RuntimeError("db down")

    monkeypatch.setattr(users, "hash_password", broken_hash)
    with pytest.raises(RuntimeError):
        admin.post("/api/admin/users", json={"name": "Léa", "login": "lea"})
    assert sftpgo.users == {}
    with session_scope() as db:
        assert db.scalar(select(func.count()).select_from(User).where(User.login == "lea")) == 0


def test_overview_lists_accounts_with_ftp_status_and_photo_totals(
    admin, make_photographer, add_photo, sftpgo
):
    lea, hugo = make_photographer("Léa"), make_photographer("Hugo")
    add_photo(lea.id, size_bytes=1000)
    add_photo(lea.id, size_bytes=500)
    admin.patch(f"/api/admin/users/{hugo.id}", json={"disabled": True})

    body = admin.get("/api/admin/users").json
    assert body["totals"] == {"photographers": 2, "active": 1, "photos": 2, "bytes": 1500}
    by_login = {u["login"]: u for u in body["users"]}
    assert by_login[lea.login]["photos"]["count"] == 2
    assert by_login[lea.login]["ftp"]["enabled"] is True
    assert by_login[hugo.login]["ftp"]["enabled"] is False
    assert by_login["admin"]["ftp"] is None


def test_user_detail(admin, photographer, add_photo):
    add_photo(photographer.id)
    r = admin.get(f"/api/admin/users/{photographer.id}")
    assert r.status_code == 200
    assert r.json["user"]["id"] == str(photographer.id) and r.json["photos"]["count"] == 1
    assert admin.get(f"/api/admin/users/{uuid.uuid4()}").status_code == 404
    admin_id = admin.get("/api/auth/me").json["user"]["id"]
    assert admin.get(f"/api/admin/users/{admin_id}").json["ftp"] is None


def test_profile_shows_activity_and_sharing_but_no_photo(admin, photographer, add_photo, sftpgo):
    private = photographer.client.post("/api/me/albums", json={"name": "Secret wedding"}).json
    public = photographer.client.post("/api/me/albums", json={"name": "Open day"}).json
    assert photographer.client.put(f"/api/me/albums/{public['id']}/share", json={}).status_code == 200
    add_photo(photographer.id, album_id=uuid.UUID(public["id"]), original_name="PRIVATE_NAME.JPG")
    add_photo(photographer.id, album_id=uuid.UUID(private["id"]))
    add_photo(photographer.id)

    r = admin.get(f"/api/admin/users/{photographer.id}/profile")
    assert r.status_code == 200
    p = r.json
    assert (p["user"]["login"], p["user"]["email"], p["user"]["name"]) == (
        photographer.login,
        photographer.email,
        "Léa Dupont",
    )
    assert p["last_login_at"] is not None  # the fixture signed them in
    assert p["photos"]["count"] == 3
    assert (p["albums"]["count"], p["albums"]["roll_count"]) == (2, 1)
    assert [(a["name"], a["count"], a["protected"]) for a in p["albums"]["shared"]] == [
        ("Open day", 1, False)
    ]
    assert p["ftp"]["exists"]
    # Counts and dates only: nothing that identifies a photo or a private album.
    body = r.get_data(as_text=True)
    assert "Secret wedding" not in body and "PRIVATE_NAME" not in body
    assert "recent" not in p["photos"] and "previews" not in body

    assert admin.get(f"/api/admin/users/{uuid.uuid4()}/profile").status_code == 404


def test_profile_of_a_new_account_is_empty(admin, make_photographer):
    p = admin.get(f"/api/admin/users/{make_photographer().id}/profile").json
    assert p["photos"]["count"] == 0 and p["imports"] == [] and p["albums"]["shared"] == []


def test_rename(admin, photographer):
    r = admin.patch(f"/api/admin/users/{photographer.id}", json={"name": "  Léa Martin "})
    assert r.status_code == 200 and r.json["user"]["name"] == "Léa Martin"
    assert admin.patch(f"/api/admin/users/{photographer.id}", json={"name": "L"}).status_code == 400


def test_suspend_closes_web_and_ftp_access_then_reactivate(app, admin, photographer, sftpgo, login):
    r = admin.patch(f"/api/admin/users/{photographer.id}", json={"disabled": True})
    assert r.status_code == 200 and r.json["user"]["disabled"] is True
    assert sftpgo.users[photographer.ftp_username]["status"] == 0
    assert photographer.client.get("/api/auth/me").status_code == 401  # sessions revoked
    r = app.test_client().post(
        "/api/auth/login", json={"login": photographer.login, "password": photographer.web_password}
    )
    assert (r.status_code, r.json["error"]) == (403, "disabled")

    admin.patch(f"/api/admin/users/{photographer.id}", json={"disabled": False})
    assert sftpgo.users[photographer.ftp_username]["status"] == 1
    login(photographer.login, photographer.web_password)


def test_rotate_ftp_password(admin, photographer, sftpgo):
    r = admin.post(f"/api/admin/users/{photographer.id}/ftp-password")
    new = r.json["ftp_password"]
    assert r.status_code == 200 and new != photographer.ftp_password
    assert sftpgo.users[photographer.ftp_username]["password"] == new


def test_reset_web_password_revokes_sessions(app, admin, photographer, login):
    r = admin.post(f"/api/admin/users/{photographer.id}/web-password")
    assert r.status_code == 200
    assert photographer.client.get("/api/auth/me").status_code == 401
    login(photographer.login, r.json["web_password"])


def test_admin_cannot_lock_themselves_out(admin):
    me = admin.get("/api/auth/me").json["user"]["id"]
    for method, path, body in [
        ("patch", f"/api/admin/users/{me}", {"disabled": True}),
        ("post", f"/api/admin/users/{me}/web-password", None),
        ("delete", f"/api/admin/users/{me}", None),
    ]:
        r = getattr(admin, method)(path, json=body)
        assert (r.status_code, r.json["error"]) == (400, "self_action"), path
    assert admin.get("/api/auth/me").status_code == 200


def test_admin_sets_the_import_preset(admin, photographer):
    r = admin.put(f"/api/admin/users/{photographer.id}/import", json={"preset": "web"})
    assert r.status_code == 200 and r.json["preset"] == "web"
    assert photographer.client.get("/api/me/space").json["import"]["max_px"] == 2048


def test_delete_removes_ftp_account_files_and_rows(
    admin, make_photographer, add_photo, sftpgo, storage, ingest_area
):
    lea, hugo = make_photographer("Léa"), make_photographer("Hugo")
    add_photo(lea.id)
    add_photo(hugo.id)
    storage.objects[f"library/{lea.id}/originals/x.jpg"] = 10
    ingest_area.files[f"{lea.ftp_username}/DSC1.JPG"] = 10

    assert admin.delete(f"/api/admin/users/{lea.id}").status_code == 200
    assert lea.ftp_username not in sftpgo.users and hugo.ftp_username in sftpgo.users
    assert ingest_area.deleted == [lea.ftp_username] and ingest_area.files == {}
    assert storage.deleted_prefixes == [f"library/{lea.id}/"] and storage.objects == {}
    with session_scope() as db:
        assert db.get(User, lea.id) is None
        assert db.scalars(select(Photo.user_id)).all() == [hugo.id]  # photos cascade, others kept
    assert lea.client.get("/api/auth/me").status_code == 401
    assert admin.delete(f"/api/admin/users/{lea.id}").status_code == 404
