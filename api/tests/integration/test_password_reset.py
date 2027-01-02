"""Forgotten password: a single-use link by e-mail, nothing revealed about who has an account."""

import hashlib
import re
from datetime import timedelta

import pytest
from sqlalchemy import text

from erclair_api.accounts import email_changes
from erclair_api.auth import password_resets
from erclair_api.db import session_scope
from erclair_api.mail import transport

from .test_metrics import sample

URL = "/api/public/password-reset"
NEW = "a brand new password"


class Outbox:
    def __init__(self):
        self.sent = []
        self.fail = False

    def __call__(self, to, subject, body, html=None, cfg=None, *, kind):
        if self.fail:
            raise transport.MailError("mail_failed", "The SMTP server could not be reached.")
        self.sent.append({"to": to, "subject": subject, "body": body, "html": html})


@pytest.fixture(autouse=True)
def unset_env(monkeypatch):
    for name in ("API_MAIL_PROVIDER", "API_MAIL_FROM", "API_SMTP_HOST", "API_PUBLIC_URL", "API_LOCALE"):
        monkeypatch.delenv(name, raising=False)
    # The e-mail is sent in the background in production; here inline, so a test can read it.
    monkeypatch.setattr(password_resets, "_run_in_background", lambda job: job())
    monkeypatch.setattr(email_changes, "_run_in_background", lambda job: job())


@pytest.fixture
def outbox(monkeypatch, admin) -> Outbox:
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


def ask(client, identifier):
    return client.post(URL, json={"identifier": identifier})


def token_in(message) -> str:
    return re.search(r"/reset-password/([\w-]+)", message["body"]).group(1)


def change_address(photographer, outbox, email):
    """The whole way: ask for it, then follow the link sent to the new address."""
    assert photographer.client.put("/api/me/email", json={"email": email}).status_code == 202
    token = re.search(r"/confirm-email/([\w-]+)", outbox.sent[-1]["body"]).group(1)
    assert photographer.client.post(f"/api/public/email-change/{token}").status_code == 200


def age_requests(by: timedelta):
    """Make every request older, to get past the cooldown."""
    with session_scope() as db:
        db.execute(text("UPDATE password_resets SET created_at = created_at - :d"), {"d": by})


def test_the_link_sets_a_new_password_and_signs_everything_out(app, outbox, photographer, login):
    other_browser = login(photographer.login, photographer.web_password)
    assert ask(app.test_client(), photographer.email).status_code == 202
    [message] = outbox.sent
    assert message["to"] == photographer.email
    assert "https://photos.example.test/reset-password/" in message["body"]
    assert photographer.login in message["body"] and photographer.login in message["html"]
    token = token_in(message)

    guest = app.test_client()
    assert guest.get(f"{URL}/{token}").status_code == 200
    r = guest.post(f"{URL}/{token}", json={"new_password": NEW})
    assert r.status_code == 200
    assert "Set-Cookie" not in r.headers  # never signs in

    assert other_browser.get("/api/auth/me").status_code == 401  # signed out everywhere
    old = guest.post(
        "/api/auth/login", json={"login": photographer.login, "password": photographer.web_password}
    )
    assert old.status_code == 401
    new = guest.post("/api/auth/login", json={"login": photographer.login, "password": NEW})
    assert new.status_code == 200


def test_a_login_works_as_well_as_an_address(app, outbox, photographer):
    ask(app.test_client(), photographer.login.upper())
    assert [m["to"] for m in outbox.sent] == [photographer.email]


def test_the_link_works_once(app, outbox, photographer):
    ask(app.test_client(), photographer.email)
    token = token_in(outbox.sent[0])
    assert app.test_client().post(f"{URL}/{token}", json={"new_password": NEW}).status_code == 200
    again = app.test_client().post(f"{URL}/{token}", json={"new_password": "yet another password"})
    assert (again.status_code, again.json["error"]) == (404, "invalid_reset")
    assert app.test_client().get(f"{URL}/{token}").status_code == 404


def test_only_a_hash_of_the_token_is_stored(app, outbox, photographer):
    ask(app.test_client(), photographer.email)
    token = token_in(outbox.sent[0])
    with session_scope() as db:
        stored = db.execute(text("SELECT token_hash FROM password_resets")).scalar_one()
    assert stored == hashlib.sha256(token.encode()).hexdigest() != token


def test_an_expired_link_is_refused(app, outbox, photographer):
    ask(app.test_client(), photographer.email)
    token = token_in(outbox.sent[0])
    with session_scope() as db:
        db.execute(text("UPDATE password_resets SET expires_at = now() - interval '1 second'"))
    assert app.test_client().get(f"{URL}/{token}").status_code == 404
    assert app.test_client().post(f"{URL}/{token}", json={"new_password": NEW}).status_code == 404


def test_a_new_request_closes_the_previous_link(app, outbox, photographer):
    ask(app.test_client(), photographer.email)
    age_requests(timedelta(minutes=5))
    ask(app.test_client(), photographer.email)
    first, second = (token_in(m) for m in outbox.sent)
    assert app.test_client().get(f"{URL}/{first}").status_code == 404
    assert app.test_client().get(f"{URL}/{second}").status_code == 200


def test_unknown_and_ineligible_accounts_get_the_same_answer_and_no_mail(
    app, outbox, admin, make_photographer, photographer
):
    suspended = make_photographer("Suspended")
    with session_scope() as db:
        db.execute(text("UPDATE users SET disabled = true WHERE login = :l"), {"l": suspended.login})
    answers = [
        ask(app.test_client(), who)
        for who in ("nobody@erclair.test", "nobody", suspended.email, "admin", "admin@erclair.test")
    ]
    assert {(r.status_code, r.get_data()) for r in answers} == {(202, answers[0].get_data())}
    assert outbox.sent == []
    # ... and the same for a real account, so the response never tells them apart.
    real = ask(app.test_client(), photographer.email)
    assert (real.status_code, real.get_data()) == (202, answers[0].get_data())


def test_nothing_is_sent_without_a_configured_mailer(app, monkeypatch, admin, photographer):
    box = Outbox()
    monkeypatch.setattr(transport, "send", box)
    assert ask(app.test_client(), photographer.email).status_code == 202
    assert box.sent == []
    assert app.test_client().get("/api/public/instance").json["password_reset"] is False


def test_the_login_page_learns_whether_the_form_is_offered(app, outbox):
    assert app.test_client().get("/api/public/instance").json["password_reset"] is True


def test_asking_again_too_soon_sends_nothing(app, outbox, photographer):
    for _ in range(3):
        assert ask(app.test_client(), photographer.email).status_code == 202
    assert len(outbox.sent) == 1


def test_at_most_a_few_messages_an_hour(app, outbox, photographer):
    for _ in range(password_resets.MAX_PER_HOUR + 2):
        ask(app.test_client(), photographer.email)
        age_requests(password_resets.COOLDOWN + timedelta(seconds=1))
    assert len(outbox.sent) == password_resets.MAX_PER_HOUR


def test_a_failed_delivery_still_answers_the_same(app, outbox, photographer):
    outbox.fail = True
    assert ask(app.test_client(), photographer.email).status_code == 202


def test_the_new_password_must_not_look_like_an_ftp_password(app, outbox, photographer):
    ask(app.test_client(), photographer.email)
    token = token_in(outbox.sent[0])
    r = app.test_client().post(f"{URL}/{token}", json={"new_password": photographer.ftp_password})
    assert (r.status_code, r.json["error"]) == (400, "password_reserved")
    short = app.test_client().post(f"{URL}/{token}", json={"new_password": "short"})
    assert short.status_code == 400 and short.json["field"] == "new_password"
    # A refused password does not burn the link.
    assert app.test_client().get(f"{URL}/{token}").status_code == 200


def test_changing_the_address_closes_the_links_sent_to_the_old_one(app, outbox, photographer):
    ask(app.test_client(), photographer.email)
    token = token_in(outbox.sent[0])
    change_address(photographer, outbox, "elsewhere@erclair.test")
    assert app.test_client().get(f"{URL}/{token}").status_code == 404


def test_changing_the_password_closes_the_links(app, outbox, photographer):
    ask(app.test_client(), photographer.email)
    token = token_in(outbox.sent[0])
    r = photographer.client.post(
        "/api/auth/password",
        json={"current_password": photographer.web_password, "new_password": "my own new password"},
    )
    assert r.status_code == 200
    assert app.test_client().get(f"{URL}/{token}").status_code == 404


def test_a_link_of_a_suspended_account_is_refused(app, outbox, photographer):
    ask(app.test_client(), photographer.email)
    token = token_in(outbox.sent[0])
    with session_scope() as db:
        db.execute(text("UPDATE users SET disabled = true WHERE login = :l"), {"l": photographer.login})
    assert app.test_client().get(f"{URL}/{token}").status_code == 404


def test_a_malformed_token_is_the_same_404(app):
    for token in ("nope", "a" * 500):
        r = app.test_client().get(f"{URL}/{token}")
        assert (r.status_code, r.json["error"]) == (404, "invalid_reset")


def test_writes_need_json(app, photographer):
    r = app.test_client().post(URL, data={"identifier": photographer.email})
    assert r.status_code in (400, 415)


def test_metrics(app, outbox, photographer):
    steps = ("requested", "sent", "completed", "invalid")
    before = {s: sample("erclair_api_password_resets_total", step=s) for s in steps}
    ask(app.test_client(), photographer.email)
    token = token_in(outbox.sent[0])
    app.test_client().post(f"{URL}/{token}", json={"new_password": NEW})
    app.test_client().get(f"{URL}/{token}")
    for step in steps:
        assert sample("erclair_api_password_resets_total", step=step) == before[step] + 1


def test_the_reset_template_is_customisable(admin, app, outbox, photographer):
    tpl = '<p>Hi {{name}} ({{login}}), {{minutes}} min</p><a href="{{link}}">Go</a>'
    assert admin.put("/api/admin/settings", json={"reset_email_html": tpl}).status_code == 200
    ask(app.test_client(), photographer.email)
    html = outbox.sent[-1]["html"]
    assert html.startswith(f"<p>Hi {photographer.name} ({photographer.login}), 60 min</p>")
    assert "Choose a new password" in outbox.sent[-1]["body"]  # the text part stays the built-in one
    assert admin.put("/api/admin/settings", json={"reset_email_html": None}).status_code == 200
    age_requests(timedelta(minutes=5))
    ask(app.test_client(), photographer.email)
    assert "/mail-banner-en.png" in outbox.sent[-1]["html"]


def test_template_values_are_escaped(admin, app, outbox, make_photographer):
    p = make_photographer("<img src=x onerror=alert(1)>")
    admin.put("/api/admin/settings", json={"reset_email_html": '{{name}}<a href="{{link}}">x</a>'})
    ask(app.test_client(), p.email)
    assert "<img" not in outbox.sent[-1]["html"]


@pytest.mark.parametrize("bad", ["<p>no link</p>", "{{link}} {{inviter}}", "{{link}} {{nope}}"])
def test_a_bad_reset_template_is_refused(admin, bad):
    r = admin.put("/api/admin/settings", json={"reset_email_html": bad})
    assert r.status_code == 400 and r.json["field"] == "reset_email_html"


def test_the_reset_preview(admin):
    r = admin.post(
        "/api/admin/mail/template/preview",
        json={"kind": "reset", "html": '<b>{{name}}</b><a href="{{link}}">x</a>'},
    )
    assert r.status_code == 200 and r.json["html"].startswith("<b>Camille</b>")
    assert "/reset-password/sample-token" in r.json["html"] and "login" in r.json["placeholders"]
    built_in = admin.post("/api/admin/mail/template/preview", json={"kind": "reset", "html": ""}).json
    assert "{{login}}" in built_in["default_template"] and "inviter" not in built_in["placeholders"]
    bad = admin.post("/api/admin/mail/template/preview", json={"kind": "reset", "html": "{{inviter}}"})
    assert bad.status_code == 400 and bad.json["field"] == "reset_email_html"
