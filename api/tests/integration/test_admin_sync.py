"""The admin always matches the deployment configuration (API_ADMIN_* is the source of truth)."""

import pytest
from sqlalchemy import select

from erclair_api.accounts.users import sync_admin
from erclair_api.auth.sessions import COOKIE
from erclair_api.db import session_scope
from erclair_api.db.models import Role, User
from erclair_api.integrations.sftpgo import SFTPGoError
from erclair_api.security.passwords import verify_password

from .conftest import ADMIN_LOGIN, ADMIN_PASSWORD


def admins() -> list[User]:
    with session_scope() as db:
        return list(db.scalars(select(User).where(User.role == Role.admin)).all())


def test_seed_creates_the_admin_without_email(admin):
    (user,) = admins()
    assert (user.login, user.email, user.role) == (ADMIN_LOGIN, None, Role.admin)


def test_seed_is_idempotent(admin, app):
    before = admins()[0].password_hash
    result = app.test_cli_runner().invoke(args=["seed"])
    assert result.exit_code == 0 and "up to date" in result.output
    assert admins()[0].password_hash == before  # not re-hashed: scrypt salts differ


def test_changing_the_password_in_config_replaces_it_and_signs_out(admin, login):
    assert admin.get("/api/auth/me").status_code == 200
    msg = sync_admin(ADMIN_LOGIN, "another-password-from-config", "")
    assert "password" in msg
    assert admin.get("/api/auth/me").status_code == 401  # old sessions revoked
    login(ADMIN_LOGIN, "another-password-from-config")
    assert not verify_password(admins()[0].password_hash, ADMIN_PASSWORD)


def test_changing_login_and_email_in_config_renames_the_same_account(admin):
    (before,) = admins()
    sync_admin("boss", ADMIN_PASSWORD, "Boss@Example.fr".lower())
    (after,) = admins()
    assert after.id == before.id and (after.login, after.email) == ("boss", "boss@example.fr")
    sync_admin("boss", ADMIN_PASSWORD, "")
    assert admins()[0].email is None  # removed from config: removed from the account


def test_config_re_enables_a_suspended_admin(admin):
    with session_scope() as db:
        db.scalars(select(User).where(User.role == Role.admin)).one().disabled = True
    sync_admin(ADMIN_LOGIN, ADMIN_PASSWORD, "")
    assert admins()[0].disabled is False


def test_a_login_used_by_a_photographer_is_refused(admin, photographer):
    with pytest.raises(ValueError, match="another account"):
        sync_admin(photographer.login, ADMIN_PASSWORD, "")
    with pytest.raises(ValueError, match="another account"):
        sync_admin(ADMIN_LOGIN, ADMIN_PASSWORD, photographer.email)


def test_seed_fails_loudly_on_a_clash(admin, photographer, app, monkeypatch):
    from dataclasses import replace

    monkeypatch.setitem(app.config, "CFG", replace(app.config["CFG"], admin_login=photographer.login))
    result = app.test_cli_runner().invoke(args=["seed"])
    assert result.exit_code != 0 and "ADMIN_" in result.output


def test_admin_cannot_change_the_password_in_the_app(admin):
    r = admin.post(
        "/api/auth/password",
        json={"current_password": ADMIN_PASSWORD, "new_password": "a-long-new-password"},
    )
    assert (r.status_code, r.json["error"]) == (403, "password_managed_by_config")
    assert admin.get_cookie(COOKIE) is not None


def test_photographer_without_email(admin, login, sftpgo):
    r = admin.post("/api/admin/users", json={"name": "Hugo Martin", "login": "hugo", "email": ""})
    assert r.status_code == 201 and r.json["user"]["email"] is None
    again = admin.post("/api/admin/users", json={"name": "Hugo Bis", "login": "hugo2"})
    assert again.status_code == 201  # several accounts without e-mail do not clash
    login("hugo", r.json["credentials"]["web_password"])


def test_seed_prepares_the_ftp_server_and_survives_it_being_down(photographer, app, sftpgo, monkeypatch):
    sftpgo.synced, sftpgo.service_ensured = ["lea"], 0
    result = app.test_cli_runner().invoke(args=["seed"])
    assert result.exit_code == 0 and "Pointed 1 FTP account(s) at the ingest area" in result.output
    assert sftpgo.service_ensured == 1
    assert str(photographer.id) in sftpgo.synced_ids  # only this instance's users

    def down(*_):
        raise SFTPGoError(503, "starting")

    monkeypatch.setattr(sftpgo, "ensure_service_account", down)
    result = app.test_cli_runner().invoke(args=["seed"])
    assert result.exit_code == 0  # the API still starts: SFTPGo may come up after it
    assert "Could not set up the FTP server's accounts" in result.output


def test_seed_warns_about_an_unusable_bucket_and_still_starts(admin, app):
    app.extensions["storage"].state = "missing"
    result = app.test_cli_runner().invoke(args=["seed"])
    assert result.exit_code == 0
    assert "S3 library bucket erclair-library is missing" in result.output
