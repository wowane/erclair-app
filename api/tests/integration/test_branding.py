"""White label through the API: pictures, the public identity, and what follows it."""

import base64
from contextlib import contextmanager

import pytest
from sqlalchemy import event

from erclair_api.db import engine

PNG = b"\x89PNG\r\n\x1a\n"


def png(width=512, height=128, extra=b"") -> bytes:
    """The smallest thing that reads as a PNG: signature + IHDR (the API reads the size, never decodes)."""
    ihdr = (13).to_bytes(4, "big") + b"IHDR" + width.to_bytes(4, "big") + height.to_bytes(4, "big")
    return PNG + ihdr + extra


def upload(client, name, data: bytes):
    return client.put(f"/api/admin/branding/{name}", json={"image": base64.b64encode(data).decode()})


def public(app):
    return app.test_client().get("/api/public/instance").json["brand"]


def test_the_default_identity(app):
    assert public(app) == {
        "name": "erclair",
        "tagline": "",
        "theme": "sage",
        "colors": None,
        "footer_text": "",
        "footer_links": [],
        "signature": True,
        "logo_name": True,
        "logo": None,
        "logo_dark": None,
        "icon": None,
    }


def test_saved_settings_are_published_to_visitors(app, admin):
    r = admin.put(
        "/api/admin/settings",
        json={
            "brand_name": "Studio Lumen",
            "theme": "lagoon",
            "footer_links": '[{"label": "Legal", "url": "https://lumen.test/legal"}]',
            "footer_signature": "false",
        },
    )
    assert r.status_code == 200, r.json
    shown = public(app)
    assert (shown["name"], shown["theme"], shown["signature"]) == ("Studio Lumen", "lagoon", False)
    assert shown["footer_links"] == [{"label": "Legal", "url": "https://lumen.test/legal"}]
    admin.put("/api/admin/settings", json={"brand_name": None, "theme": None})
    assert (public(app)["name"], public(app)["theme"]) == ("erclair", "sage")


def test_custom_colours_are_published(app, admin):
    # Chosen without any colour: the default theme stays.
    admin.put("/api/admin/settings", json={"theme": "custom"})
    assert public(app)["theme"] == "sage"
    r = admin.put("/api/admin/settings", json={"theme_colors": "#1f4e68 #f0d9a8 #eef2f4"})
    assert r.status_code == 200, r.json
    assert public(app)["theme"] == "custom"
    assert public(app)["colors"] == {"brand": "#1f4e68", "accent": "#f0d9a8", "background": "#eef2f4"}
    r = admin.put("/api/admin/settings", json={"theme_colors": "#ffffff #f0d9a8 #eef2f4"})
    assert r.status_code == 400 and r.json["field"] == "theme_colors"


def test_pictures_are_uploaded_served_and_removed(app, admin):
    first = png(extra=b"one")
    r = upload(admin, "logo", first)
    assert r.status_code == 200, r.json
    path = r.json["logo"]
    assert path.startswith("/api/public/instance/assets/logo?v=") and public(app)["logo"] == path

    served = app.test_client().get(path)
    assert served.data == first and served.content_type == "image/png"
    assert served.headers["X-Content-Type-Options"] == "nosniff"
    assert "immutable" in served.headers["Cache-Control"]

    # The address follows the picture, so no cache keeps showing the old one.
    assert upload(admin, "logo", png(extra=b"two")).json["logo"] != path
    assert admin.delete("/api/admin/branding/logo").json["logo"] is None
    assert app.test_client().get(path).status_code == 404


def test_pictures_do_not_weigh_on_the_settings_listing(admin):
    upload(admin, "icon", png(512, 512))
    keys = {s["key"] for s in admin.get("/api/admin/settings").json["settings"]}
    assert "brand_icon" not in keys and "brand_name" in keys


@pytest.mark.parametrize(
    "name,data",
    [
        ("logo", b"<svg xmlns='http://www.w3.org/2000/svg'/>"),
        ("logo", b"\xff\xd8\xff\xe0 a jpeg"),
        ("logo", png(1025, 100)),
        ("icon", png(600, 600)),
        ("logo", png(extra=b"x" * (512 * 1024))),
    ],
)
def test_only_bounded_png_pictures_get_in(admin, name, data):
    r = upload(admin, name, data)
    assert r.status_code == 400 and r.json["error"] == "invalid_image", r.json


def test_unknown_picture(app, admin):
    assert upload(admin, "mail_banner", png()).status_code == 404
    assert app.test_client().get("/api/public/instance/assets/smtp_password").status_code == 404


def test_changing_the_identity_is_admin_only(app, photographer):
    for client, status in ((app.test_client(), 401), (photographer.client, 403)):
        assert upload(client, "logo", png()).status_code == status
        assert client.delete("/api/admin/branding/logo").status_code == status
        assert client.put("/api/admin/settings", json={"brand_name": "x"}).status_code == status


def test_an_own_identity_drops_erclairs_banner(admin, monkeypatch):
    monkeypatch.delenv("API_LOCALE", raising=False)
    admin.put("/api/admin/settings", json={"brand_name": "Lumen"})
    assert admin.get("/api/admin/mail/banner").json == {"custom": False, "path": None}
    html = admin.post("/api/admin/mail/template/preview", json={"html": ""}).json["html"]
    assert "mail-banner" not in html and "Lumen" in html


def test_authenticator_apps_show_the_instance_name(admin, photographer):
    admin.put("/api/admin/settings", json={"brand_name": "Lumen: Studio"})
    r = photographer.client.post("/api/me/mfa/totp", json={"password": photographer.web_password})
    assert r.status_code == 200, r.json
    assert "issuer=Lumen%20%20Studio" in r.json["uri"]


@contextmanager
def statements():
    """The SQL sent while the block runs."""
    seen: list[str] = []

    def record(conn, cursor, statement, *args):
        seen.append(statement)

    event.listen(engine(), "before_cursor_execute", record)
    try:
        yield seen
    finally:
        event.remove(engine(), "before_cursor_execute", record)


def test_every_page_reads_the_instance_in_two_queries(app):
    with statements() as seen:
        assert app.test_client().get("/api/public/instance").status_code == 200
    # The settings once, the pictures' fingerprints once.
    assert len(seen) == 2, seen


def test_the_settings_are_read_afresh_by_the_next_request(app, admin):
    assert public(app)["name"] == "erclair"
    answer = admin.put("/api/admin/settings", json={"brand_name": "Lumen"}).json
    assert {s["key"]: s["value"] for s in answer["settings"]}["brand_name"] == "Lumen"
    assert public(app)["name"] == "Lumen"
