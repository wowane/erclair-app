"""Instance settings: changed by the admin unless the environment already decides."""

import pytest


def put(client, **body):
    return client.put("/api/admin/settings", json=body)


def by_key(response):
    return {s["key"]: s for s in response.json["settings"]}


@pytest.fixture(autouse=True)
def unset_env(monkeypatch):
    monkeypatch.delenv("API_LOCALE", raising=False)
    monkeypatch.delenv("API_CAMERA_TIMEZONE", raising=False)
    for name in (
        "API_MAIL_PROVIDER",
        "API_MAIL_FROM",
        "API_SMTP_HOST",
        "API_SMTP_PORT",
        "API_SMTP_SECURITY",
        "API_SMTP_USER",
        "API_SMTP_PASSWORD",
        "API_MAIL_API_KEY",
        "API_PUBLIC_URL",
        "API_SIGNUP_ENABLED",
    ):
        monkeypatch.delenv(name, raising=False)


def test_closed_to_photographers_and_strangers(app, photographer):
    assert photographer.client.get("/api/admin/settings").status_code == 403
    assert put(photographer.client, locale="fr").status_code == 403
    assert app.test_client().get("/api/admin/settings").status_code == 401


def test_defaults(admin):
    s = by_key(admin.get("/api/admin/settings"))
    assert s["locale"] == {
        "key": "locale",
        "env": "API_LOCALE",
        "value": "en",
        "source": "default",
        "locked": False,
        "default": "en",
        "choices": ["en", "fr"],
        "secret": False,
    }
    assert s["camera_timezone"]["value"] == "Europe/Paris" and s["camera_timezone"]["choices"] is None


def test_change_and_reset(admin, app):
    r = put(admin, locale="fr", camera_timezone="America/Montreal")
    assert r.status_code == 200
    s = by_key(r)
    assert (s["locale"]["value"], s["locale"]["source"]) == ("fr", "admin")
    assert s["camera_timezone"]["value"] == "America/Montreal"

    # Every page, signed in or not, then speaks the new language.
    instance = app.test_client().get("/api/public/instance").json
    assert instance.pop("brand")["name"] == "erclair"
    assert instance == {"locale": "fr", "password_reset": False, "signup": False, "analytics_script": ""}

    # A partial update leaves the other setting alone; null restores the default.
    s = by_key(put(admin, locale=None))
    assert (s["locale"]["value"], s["locale"]["source"]) == ("en", "default")
    assert s["camera_timezone"]["value"] == "America/Montreal"


def test_environment_locks_the_setting(admin, app, monkeypatch):
    monkeypatch.setenv("API_LOCALE", "fr")
    s = by_key(admin.get("/api/admin/settings"))["locale"]
    assert (s["value"], s["source"], s["locked"]) == ("fr", "env", True)
    r = put(admin, locale="en")
    assert r.status_code == 409
    assert r.json["error"] == "setting_locked" and r.json["field"] == "locale"
    instance = app.test_client().get("/api/public/instance").json
    assert instance.pop("brand")["name"] == "erclair"
    assert instance == {"locale": "fr", "password_reset": False, "signup": False, "analytics_script": ""}


@pytest.mark.parametrize(
    "body", [{"locale": "de"}, {"camera_timezone": "Mars/Base"}, {"camera_timezone": ""}]
)
def test_invalid_values_are_refused(admin, body):
    r = put(admin, **body)
    assert r.status_code == 400
    assert r.json["error"] == "invalid_input" and r.json["field"] == next(iter(body))
    assert by_key(admin.get("/api/admin/settings"))["locale"]["source"] == "default"


def test_writes_need_json(admin):
    r = admin.put("/api/admin/settings", data="locale=fr", content_type="text/plain")
    assert r.status_code == 415


def test_secrets_are_encrypted_and_never_returned(admin):
    from sqlalchemy import text

    from erclair_api.db import session_scope

    r = put(admin, smtp_password="hunter2-very-secret")
    s = by_key(r)["smtp_password"]
    assert s["secret"] is True and s["set"] is True and s["value"] is None and s["default"] is None
    assert "hunter2" not in r.get_data(as_text=True)
    with session_scope() as db:
        stored = db.execute(
            text("SELECT value FROM instance_settings WHERE key = 'smtp_password'")
        ).scalar_one()
    assert "hunter2" not in stored

    s = by_key(put(admin, smtp_password=None))["smtp_password"]
    assert s["set"] is False
    assert by_key(put(admin, mail_api_key="   "))["mail_api_key"]["set"] is False  # blank is no secret


def test_a_secret_in_the_environment_is_locked_and_not_echoed(admin, monkeypatch):
    monkeypatch.setenv("API_MAIL_API_KEY", "key_from_env")
    r = admin.get("/api/admin/settings")
    s = by_key(r)["mail_api_key"]
    assert (s["locked"], s["set"], s["value"]) == (True, True, None)
    assert "key_from_env" not in r.get_data(as_text=True)
    assert put(admin, mail_api_key="x").status_code == 409


def test_mail_settings_are_validated_and_reported(admin, monkeypatch):
    for name in ("API_MAIL_PROVIDER", "API_SMTP_HOST", "API_PUBLIC_URL"):
        monkeypatch.delenv(name, raising=False)
    assert put(admin, mail_provider="sendgrid").json["field"] == "mail_provider"
    assert put(admin, smtp_port=70000).json["field"] == "smtp_port"
    assert put(admin, public_url="javascript:alert(1)").status_code == 400
    s = by_key(put(admin, smtp_port=465, smtp_security="tls"))
    assert (s["smtp_port"]["value"], s["smtp_security"]["value"]) == ("465", "tls")
    # The system page lists the API-side variables, secrets only as set or not.
    put(admin, smtp_password="pw", smtp_host="smtp.example.test")
    api = {e["name"]: e for e in admin.get("/api/admin/system").json["api"]["config"]}
    assert api["API_SMTP_HOST"]["value"] == "smtp.example.test" and api["API_SMTP_HOST"]["group"] == "mail"
    assert api["API_SMTP_PASSWORD"] == {
        "group": "mail",
        "name": "API_SMTP_PASSWORD",
        "value": None,
        "secret": True,
        "set": True,
        "default": True,
    }
    assert api["API_PUBLIC_URL"]["group"] == "auth"


def test_analytics_script_reaches_every_page(admin, app):
    snippet = '<script defer src="https://stats.example.com/script.js" data-website-id="abc"></script>'
    assert put(admin, analytics_script=f"  {snippet}\n").status_code == 200
    assert app.test_client().get("/api/public/instance").json["analytics_script"] == snippet
    assert put(admin, analytics_script=None).status_code == 200
    assert app.test_client().get("/api/public/instance").json["analytics_script"] == ""


@pytest.mark.parametrize("bad", ["<img src=x>", "x" * 20_001, "a\0b"])
def test_analytics_script_refuses_unusable_values(admin, bad):
    r = put(admin, analytics_script=bad)
    assert r.status_code == 400 and r.json["field"] == "analytics_script"
