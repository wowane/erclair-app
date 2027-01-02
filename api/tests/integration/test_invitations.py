"""Inviting photographers: single-use links, e-mail delivery, and the sign-up that follows."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

from erclair_api.db import session_scope
from erclair_api.mail import transport


class Outbox:
    def __init__(self):
        self.sent = []
        self.fail = False

    def __call__(self, to, subject, body, html=None, cfg=None, *, kind):
        if self.fail:
            raise transport.MailError(
                "mail_failed", "The SMTP server could not be reached or refused the message."
            )
        self.sent.append({"to": to, "subject": subject, "body": body, "html": html})


@pytest.fixture(autouse=True)
def unset_env(monkeypatch):
    for name in (
        "API_MAIL_PROVIDER",
        "API_MAIL_FROM",
        "API_SMTP_HOST",
        "API_PUBLIC_URL",
        "API_LOCALE",
        "API_INVITATION_VALID_DAYS",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def outbox(monkeypatch, admin) -> Outbox:
    """E-mail set up through the admin API (SMTP), with the transport replaced by a recorder."""
    box = Outbox()
    monkeypatch.setattr(transport, "send", box)
    r = admin.put(
        "/api/admin/settings",
        json={
            "public_url": "https://photos.example.test/",
            "mail_provider": "smtp",
            "mail_from": "erclair <noreply@example.test>",
            "smtp_host": "smtp.example.test",
        },
    )
    assert r.status_code == 200, r.json
    return box


def invite(admin, email="new@erclair.test", **body):
    return admin.post("/api/admin/invitations", json={"email": email, **body})


def token_of(link: str) -> str:
    return link.rsplit("/invite/", 1)[1]


def accept(client, token, **body):
    payload = {"name": "Nina Neuve", "login": "nina", "password": "a-long-enough-password", **body}
    return client.post(f"/api/public/invitations/{token}/accept", json=payload)


def test_closed_to_photographers_and_strangers(app, photographer):
    for client in (photographer.client, app.test_client()):
        assert client.get("/api/admin/invitations").status_code in (401, 403)
        assert client.post("/api/admin/invitations", json={"email": "a@b.test"}).status_code in (401, 403)


def test_invite_sends_the_link_by_email(admin, outbox):
    r = invite(admin, name="Nina")
    assert r.status_code == 201
    link = r.json["link"]
    assert link.startswith("https://photos.example.test/invite/")  # trailing slash of the setting is gone
    assert r.json["email"] == {"status": "sent"}
    assert r.json["invitation"]["status"] == "pending" and r.json["invitation"]["last_sent_at"]
    (mail_sent,) = outbox.sent
    assert mail_sent["to"] == "new@erclair.test" and link in mail_sent["body"]


def test_only_the_hash_of_the_token_is_stored(admin, outbox):
    link = invite(admin).json["link"]
    with session_scope() as db:
        stored = db.execute(text("SELECT token_hash FROM invitations")).scalar_one()
    assert token_of(link) not in stored and len(stored) == 64


def test_without_email_the_link_is_still_created(admin):
    r = invite(admin)
    assert r.status_code == 201 and r.json["email"] == {"status": "not_configured"}
    assert r.json["invitation"]["last_sent_at"] is None


def test_a_failed_send_keeps_the_invitation(admin, outbox):
    outbox.fail = True
    r = invite(admin)
    assert r.status_code == 201
    assert r.json["email"]["status"] == "failed" and r.json["email"]["error"] == "mail_failed"
    assert r.json["invitation"]["status"] == "pending" and r.json["link"]


@pytest.mark.parametrize("email", ["", "nope", "a@b", "a b@c.test"])
def test_invalid_addresses_are_refused(admin, email):
    r = invite(admin, email)
    assert r.status_code == 400 and r.json["field"] == "email"


def test_one_open_invitation_per_address(admin):
    invite(admin)
    r = invite(admin, "NEW@erclair.test")
    assert r.status_code == 409 and r.json["error"] == "invitation_pending"


def test_existing_accounts_cannot_be_invited(admin, photographer):
    r = invite(admin, photographer.email)
    assert r.status_code == 409 and r.json["error"] == "email_taken"


def test_sign_up_creates_the_account_and_signs_in(admin, app, sftpgo):
    link = invite(admin, name="Nina").json["link"]
    guest = app.test_client()
    assert guest.get(f"/api/public/invitations/{token_of(link)}").json["email"] == "new@erclair.test"

    r = accept(guest, token_of(link))
    assert r.status_code == 201
    user = r.json["user"]
    assert (user["login"], user["email"], user["role"]) == ("nina", "new@erclair.test", "photographer")
    assert user["ftp_username"] in sftpgo.users
    assert "web_password" not in r.json["credentials"] and r.json["credentials"]["ftp_password"]
    assert guest.get("/api/auth/me").json["user"]["login"] == "nina"  # session cookie set

    # The chosen password works on a fresh browser.
    fresh = app.test_client()
    assert (
        fresh.post(
            "/api/auth/login", json={"login": "nina", "password": "a-long-enough-password"}
        ).status_code
        == 200
    )
    (inv,) = admin.get("/api/admin/invitations").json["invitations"]
    assert inv["status"] == "accepted"


def test_a_link_works_once(admin, app):
    token = token_of(invite(admin).json["link"])
    assert accept(app.test_client(), token).status_code == 201
    again = accept(app.test_client(), token, login="other")
    assert again.status_code == 404 and again.json["error"] == "invalid_invitation"
    assert app.test_client().get(f"/api/public/invitations/{token}").status_code == 404


def test_unknown_links_are_all_the_same_404(app):
    r = app.test_client().get("/api/public/invitations/not-a-token")
    assert (r.status_code, r.json["error"]) == (404, "invalid_invitation")


def test_expired_links_are_refused(admin, app):
    token = token_of(invite(admin).json["link"])
    with session_scope() as db:
        db.execute(
            text("UPDATE invitations SET expires_at = :t"), {"t": datetime.now(UTC) - timedelta(minutes=1)}
        )
    assert app.test_client().get(f"/api/public/invitations/{token}").status_code == 404
    assert accept(app.test_client(), token).status_code == 404
    assert admin.get("/api/admin/invitations").json["invitations"][0]["status"] == "expired"
    # An expired invitation does not block a new one to the same address.
    assert invite(admin).status_code == 201


def test_a_refused_sign_up_leaves_the_link_usable(admin, app):
    token = token_of(invite(admin).json["link"])
    bad = accept(app.test_client(), token, password="short")
    assert bad.status_code == 400 and bad.json["field"] == "password"
    clash = accept(app.test_client(), token, login="admin")
    assert clash.status_code == 409 and clash.json["error"] == "login_taken"
    assert accept(app.test_client(), token).status_code == 201  # released after the failure


def test_resend_replaces_the_link(admin, app, outbox):
    first = invite(admin).json
    inv_id = first["invitation"]["id"]
    second = admin.post(f"/api/admin/invitations/{inv_id}/resend").json
    assert second["link"] != first["link"] and second["email"] == {"status": "sent"}
    assert len(outbox.sent) == 2
    assert app.test_client().get(f"/api/public/invitations/{token_of(first['link'])}").status_code == 404
    assert accept(app.test_client(), token_of(second["link"])).status_code == 201


def test_revoke(admin, app):
    r = invite(admin).json
    assert admin.delete(f"/api/admin/invitations/{r['invitation']['id']}").status_code == 200
    assert app.test_client().get(f"/api/public/invitations/{token_of(r['link'])}").status_code == 404
    assert admin.get("/api/admin/invitations").json["invitations"][0]["status"] == "revoked"
    assert admin.post(f"/api/admin/invitations/{r['invitation']['id']}/resend").status_code == 409
    assert invite(admin).status_code == 201  # the address is free again


def test_accepted_invitations_cannot_be_revoked(admin, app):
    r = invite(admin).json
    accept(app.test_client(), token_of(r["link"]))
    assert admin.delete(f"/api/admin/invitations/{r['invitation']['id']}").status_code == 409


def test_listing_puts_open_invitations_first_and_reports_mail(admin, outbox):
    invite(admin, "a@erclair.test")
    done = invite(admin, "b@erclair.test").json
    admin.delete(f"/api/admin/invitations/{done['invitation']['id']}")
    body = admin.get("/api/admin/invitations").json
    assert [i["status"] for i in body["invitations"]] == ["pending", "revoked"]
    assert body["mail"] == {"provider": "smtp", "ready": True}


def test_mail_test_endpoint(admin, outbox):
    r = admin.post("/api/admin/mail/test", json={"to": "me@erclair.test"})
    assert r.status_code == 200 and outbox.sent[0]["to"] == "me@erclair.test"
    assert admin.post("/api/admin/mail/test", json={}).json["field"] == "to"  # the admin has no e-mail here
    outbox.fail = True
    r = admin.post("/api/admin/mail/test", json={"to": "me@erclair.test"})
    assert r.status_code == 502 and r.json["error"] == "mail_failed"


def test_mail_test_without_configuration(admin):
    r = admin.post("/api/admin/mail/test", json={"to": "me@erclair.test"})
    assert r.status_code == 409 and r.json["error"] == "mail_not_configured"


def days_left(admin, inv_id) -> float:
    inv = next(i for i in admin.get("/api/admin/invitations").json["invitations"] if i["id"] == inv_id)
    return (datetime.fromisoformat(inv["expires_at"]) - datetime.now(UTC)).total_seconds() / 86400


def test_validity_defaults_to_a_week_and_follows_the_setting(admin, outbox):
    first = invite(admin).json
    assert 6.9 < days_left(admin, first["invitation"]["id"]) <= 7
    assert "7 days" in outbox.sent[-1]["body"]

    assert admin.put("/api/admin/settings", json={"invitation_days": "30"}).status_code == 200
    second = invite(admin, "other@erclair.test").json
    assert 29.9 < days_left(admin, second["invitation"]["id"]) <= 30
    assert "30 days" in outbox.sent[-1]["body"]
    # A re-send starts a fresh period of the current length.
    again = admin.post(f"/api/admin/invitations/{first['invitation']['id']}/resend").json
    assert 29.9 < days_left(admin, again["invitation"]["id"]) <= 30


@pytest.mark.parametrize("bad", ["0", "91", "-1", "abc", "1.5", ""])
def test_validity_must_be_between_1_and_90_days(admin, bad):
    r = admin.put("/api/admin/settings", json={"invitation_days": bad})
    assert r.status_code == 400 and r.json["field"] == "invitation_days"


def test_validity_variable_locks_the_setting(admin, monkeypatch):
    monkeypatch.setenv("API_INVITATION_VALID_DAYS", "3")
    r = admin.put("/api/admin/settings", json={"invitation_days": "10"})
    assert r.status_code == 409 and r.json["error"] == "setting_locked"
    assert 2.9 < days_left(admin, invite(admin).json["invitation"]["id"]) <= 3


def test_the_saved_template_shapes_the_html_part(admin, outbox):
    tpl = '<h1>Hi from {{ inviter }}</h1><a href="{{link}}">Go</a> {{days}} d'
    assert admin.put("/api/admin/settings", json={"invitation_email_html": tpl}).status_code == 200
    invite(admin)
    html = outbox.sent[-1]["html"]
    assert html.startswith("<h1>Hi from ") and 'href="https://photos.example.test/invite/' in html
    assert html.endswith("7 d")
    assert "Create my account" in outbox.sent[-1]["body"]  # the text part stays the built-in one
    # Back to the built-in message.
    assert admin.put("/api/admin/settings", json={"invitation_email_html": None}).status_code == 200
    invite(admin, "other@erclair.test")
    assert "/mail-banner-en.png" in outbox.sent[-1]["html"]


@pytest.mark.parametrize("bad", ["<p>no link</p>", "{{link}} {{nope}}"])
def test_a_bad_template_is_refused_when_saved(admin, bad):
    r = admin.put("/api/admin/settings", json={"invitation_email_html": bad})
    assert r.status_code == 400 and r.json["field"] == "invitation_email_html"


def test_the_template_preview(admin):
    r = admin.post(
        "/api/admin/mail/template/preview", json={"html": '<b>{{inviter}}</b><a href="{{link}}">x</a>'}
    )
    assert r.status_code == 200 and r.json["html"].startswith("<b>Camille</b>")
    assert "sample-token" in r.json["html"] and "link" in r.json["placeholders"]
    built_in = admin.post("/api/admin/mail/template/preview", json={"html": ""}).json
    assert "/mail-banner-en.png" in built_in["html"] and "{{link}}" in built_in["default_template"]
    assert admin.post("/api/admin/mail/template/preview", json={"html": "nope"}).status_code == 400


def test_the_template_preview_is_admin_only(app, photographer):
    body = {"html": ""}
    assert app.test_client().post("/api/admin/mail/template/preview", json=body).status_code in (401, 403)
    assert photographer.client.post("/api/admin/mail/template/preview", json=body).status_code in (401, 403)


def png(width=1120, height=320, extra=b"") -> bytes:
    """The smallest thing that reads as a PNG: signature + IHDR (the API reads the size, never decodes)."""
    return (
        b"\x89PNG\r\n\x1a\n"
        + (13).to_bytes(4, "big")
        + b"IHDR"
        + width.to_bytes(4, "big")
        + height.to_bytes(4, "big")
        + extra
    )


def b64(data: bytes) -> str:
    import base64

    return base64.b64encode(data).decode()


def test_by_default_the_banner_is_the_web_apps_static_file(app, admin):
    state = admin.get("/api/admin/mail/banner").json
    assert state == {"custom": False, "path": "/mail-banner-en.png"}
    assert app.test_client().get("/api/public/mail/banner").status_code == 404  # nothing uploaded
    admin.put("/api/admin/settings", json={"locale": "fr"})
    assert admin.get("/api/admin/mail/banner").json["path"] == "/mail-banner-fr.png"


def test_the_admin_replaces_and_restores_the_banner(app, admin):
    mine = png(extra=b"mine")
    r = admin.put("/api/admin/mail/banner", json={"image": b64(mine)})
    assert r.status_code == 200 and r.json["custom"] is True
    assert r.json["path"].startswith("/api/public/mail/banner?v=")
    served = app.test_client().get("/api/public/mail/banner")
    assert served.data == mine and served.content_type == "image/png"
    assert served.headers["Cache-Control"].startswith("public")
    assert served.headers["X-Content-Type-Options"] == "nosniff"
    assert admin.delete("/api/admin/mail/banner").json == {"custom": False, "path": "/mail-banner-en.png"}
    assert app.test_client().get("/api/public/mail/banner").status_code == 404


def test_the_banner_address_in_the_mail_follows_the_picture(admin, outbox):
    invite(admin)
    assert "https://photos.example.test/mail-banner-en.png" in outbox.sent[-1]["html"]
    admin.put("/api/admin/mail/banner", json={"image": b64(png(extra=b"v2"))})
    invite(admin, "other@erclair.test")
    assert "https://photos.example.test/api/public/mail/banner?v=" in outbox.sent[-1]["html"]


@pytest.mark.parametrize(
    "bad",
    [
        b"<svg xmlns='http://www.w3.org/2000/svg'/>",
        b"GIF89a....",
        png(width=5000),
        png(width=0),
        png(extra=b"x" * 310_000),  # over MAX_BYTES (300 KB)
    ],
)
def test_the_banner_must_be_a_reasonable_png_or_jpeg(admin, bad):
    r = admin.put("/api/admin/mail/banner", json={"image": b64(bad)})
    assert r.status_code == 400 and r.json["error"] == "invalid_banner"
    assert admin.put("/api/admin/mail/banner", json={"image": "!!not base64!!"}).status_code == 400


def test_changing_the_banner_is_admin_only(app, photographer):
    for client in (app.test_client(), photographer.client):
        assert client.put("/api/admin/mail/banner", json={"image": b64(png())}).status_code in (401, 403)
        assert client.delete("/api/admin/mail/banner").status_code in (401, 403)


def test_a_chosen_web_password_cannot_look_like_an_ftp_password(admin, app):
    """The camera's password is never the web password: the FTP shape is reserved, and the link stays usable."""
    token = token_of(invite(admin).json["link"])
    guest = app.test_client()
    r = accept(guest, token, password="abcdefghjkmnpqrs")  # 16 camera-alphabet characters
    assert (r.status_code, r.json["error"], r.json["field"]) == (400, "password_reserved", "password")
    assert accept(guest, token).status_code == 201
