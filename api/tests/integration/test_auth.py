"""Sessions, login guards and the cross-cutting HTTP conventions (CSRF, JSON errors)."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from erclair_api.auth.sessions import COOKIE
from erclair_api.db import session_scope
from erclair_api.db.models import Session
from erclair_api.security.passwords import session_id_from_token


def session_cookie(client):
    return client.get_cookie(COOKIE)


def test_login_sets_a_hardened_cookie_and_stores_only_its_hash(app, photographer):
    client = app.test_client()
    r = client.post(
        "/api/auth/login", json={"login": photographer.login, "password": photographer.web_password}
    )
    assert r.status_code == 200
    assert r.json["user"]["login"] == photographer.login and "password_hash" not in r.json["user"]

    header = r.headers["Set-Cookie"]
    assert "HttpOnly" in header and "SameSite=Lax" in header and "Path=/" in header
    token = session_cookie(client).value
    with session_scope() as db:
        stored = db.scalars(select(Session.id).where(Session.user_id == photographer.id)).all()
    assert session_id_from_token(token) in stored and token not in stored


def test_login_ignores_case_and_spaces(app, photographer):
    r = app.test_client().post(
        "/api/auth/login",
        json={"login": f"  {photographer.login.upper()} ", "password": photographer.web_password},
    )
    assert r.status_code == 200


@pytest.mark.parametrize("login_known", [True, False])
def test_wrong_credentials_do_not_reveal_whether_the_account_exists(app, photographer, login_known):
    login = photographer.login if login_known else "nobody"
    r = app.test_client().post("/api/auth/login", json={"login": login, "password": "wrong-password"})
    assert r.status_code == 401
    assert r.json == {"error": "invalid_credentials", "message": "Incorrect login or password."}


def test_login_validates_its_input(app):
    r = app.test_client().post("/api/auth/login", json={"login": "a"})
    assert r.status_code == 400 and r.json["error"] == "invalid_input" and r.json["field"] == "password"


def test_me_requires_a_session(app, photographer):
    assert app.test_client().get("/api/auth/me").json["error"] == "unauthenticated"
    me = photographer.client.get("/api/auth/me")
    assert me.status_code == 200 and me.json["user"]["role"] == "photographer"
    assert me.json["api_version"] == "dev"


def test_me_reports_the_api_version(photographer, monkeypatch):
    monkeypatch.setenv("APP_VERSION", "1.2.3")
    assert photographer.client.get("/api/auth/me").json["api_version"] == "1.2.3"


def test_logout_revokes_the_session_server_side(photographer):
    client = photographer.client
    token = session_cookie(client).value
    assert client.post("/api/auth/logout").status_code == 200
    assert session_cookie(client) is None
    client.set_cookie(COOKIE, token)  # replaying the old cookie must not work
    assert client.get("/api/auth/me").status_code == 401


def test_expired_session_is_rejected(photographer):
    with session_scope() as db:
        db.execute(
            update(Session)
            .where(Session.user_id == photographer.id)
            .values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
    assert photographer.client.get("/api/auth/me").status_code == 401


def test_forged_cookie_is_rejected(app):
    client = app.test_client()
    client.set_cookie(COOKIE, "forged-token")
    assert client.get("/api/auth/me").status_code == 401


def test_change_password(app, login, photographer):
    client = photographer.client
    r = client.post("/api/auth/password", json={"current_password": "nope", "new_password": "a-long-new-one"})
    assert (r.status_code, r.json["error"], r.json["field"]) == (400, "wrong_password", "current_password")

    r = client.post(
        "/api/auth/password", json={"current_password": photographer.web_password, "new_password": "short"}
    )
    assert (r.status_code, r.json["field"]) == (400, "new_password")

    r = client.post(
        "/api/auth/password",
        json={"current_password": photographer.web_password, "new_password": "a-long-new-one"},
    )
    assert r.status_code == 200
    login(photographer.login, "a-long-new-one")
    old = app.test_client().post(
        "/api/auth/login", json={"login": photographer.login, "password": photographer.web_password}
    )
    assert old.status_code == 401


def test_writes_must_be_json(photographer):
    """CSRF guard: a cross-site <form> cannot send application/json without a CORS preflight."""
    r = photographer.client.post(
        "/api/me/albums", data="name=Hijack", content_type="application/x-www-form-urlencoded"
    )
    assert (r.status_code, r.json["error"]) == (415, "json_required")
    r = photographer.client.post("/api/me/albums", data='{"name": "Hijack"}', content_type="text/plain")
    assert r.status_code == 415


def test_unknown_routes_answer_json(app):
    r = app.test_client().get("/api/nope")
    assert r.status_code == 404 and r.json == {"error": "not_found", "message": "Resource not found."}


def test_health(app):
    r = app.test_client().get("/api/health")
    expected = {"status": "ok", "sftpgo": True, "ingest": "ok", "s3": {"library": "ok"}}
    assert r.status_code == 200 and r.json == expected


def test_health_stays_up_when_storage_cannot_be_used(app):
    app.extensions["storage"].state = "access_denied"
    app.extensions["ingest_area"].state = "unreachable"
    r = app.test_client().get("/api/health")
    assert r.status_code == 200
    assert (r.json["ingest"], r.json["s3"]) == ("unreachable", {"library": "access_denied"})


def test_change_password_refuses_the_ftp_password_shape(photographer):
    r = photographer.client.post(
        "/api/auth/password",
        json={"current_password": photographer.web_password, "new_password": "abcdefghjkmnpqrs"},
    )
    assert (r.status_code, r.json["error"], r.json["field"]) == (400, "password_reserved", "new_password")
