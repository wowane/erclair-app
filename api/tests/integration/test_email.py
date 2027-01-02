"""A photographer can change their e-mail address, once the new one is confirmed, and nothing else about how they
sign in. Nobody can claim somebody else's mailbox, nor have messages sent to it again and again."""

import hashlib
import re
from datetime import timedelta

import pytest
from sqlalchemy import text

from erclair_api.accounts import email_changes, signups
from erclair_api.auth import password_resets
from erclair_api.auth.mfa import email_code
from erclair_api.db import session_scope
from erclair_api.mail import transport

from .test_metrics import sample
from .test_password_reset import Outbox
from .test_signup import MAIL, age, ask, configure, count

URL = "/api/public/email-change"


@pytest.fixture(autouse=True)
def unset_env(monkeypatch):
    for name in ("API_MAIL_PROVIDER", "API_MAIL_FROM", "API_SMTP_HOST", "API_PUBLIC_URL", "API_LOCALE"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def outbox(monkeypatch, admin) -> Outbox:
    """E-mail set up, and messages kept here instead of sent."""
    box = Outbox()
    monkeypatch.setattr(transport, "send", box)
    for module in (email_changes, signups, password_resets, email_code):
        monkeypatch.setattr(module, "_run_in_background", lambda job: job())
    configure(admin, **MAIL)
    return box


def put(client, email):
    return client.put("/api/me/email", json={"email": email})


def token_in(message) -> str:
    return re.search(r"/confirm-email/([\w-]+)", message["body"]).group(1)


def confirm(app, token):
    return app.test_client().post(f"{URL}/{token}")


def current(photographer):
    return photographer.client.get("/api/auth/me").json["user"]["email"]


# -- without e-mail: nothing can be sent, nothing to confirm with ------------------------------


def test_change_email(photographer):
    r = put(photographer.client, " New@Example.FR ")
    assert r.status_code == 200 and r.json["user"]["email"] == "new@example.fr" and r.json["pending"] is False
    assert r.json["user"]["login"] == photographer.login
    assert current(photographer) == "new@example.fr"


def test_email_can_be_removed(photographer):
    assert put(photographer.client, "").json["user"]["email"] is None


def test_email_must_be_valid_and_free(photographer, make_photographer):
    other = make_photographer()
    r = put(photographer.client, other.email)
    assert (r.status_code, r.json["error"], r.json["field"]) == (409, "email_taken", "email")
    r = put(photographer.client, "nope")
    assert (r.status_code, r.json["error"], r.json["field"]) == (400, "invalid_input", "email")
    assert put(photographer.client, photographer.email).status_code == 200  # unchanged is fine


def test_login_cannot_be_changed(photographer):
    put(photographer.client, "x@example.fr")
    r = photographer.client.put("/api/me/email", json={"email": "x@example.fr", "login": "other"})
    assert photographer.client.get("/api/auth/me").json["user"]["login"] == photographer.login
    assert r.status_code == 200


def test_admin_email_is_managed_by_the_deployment(admin):
    r = put(admin, "x@example.fr")
    assert (r.status_code, r.json["error"]) == (400, "managed_by_deployment")


def test_email_requires_a_session(app):
    assert put(app.test_client(), "x@example.fr").status_code == 401


# -- confirming ------------------------------------------------------------------------------


def test_the_new_address_waits_for_its_link(app, admin, outbox, photographer):
    r = put(photographer.client, "New@erclair.test")
    assert r.status_code == 202 and r.json["pending"] is True
    assert r.json["user"]["email"] == current(photographer) == photographer.email
    [message] = outbox.sent
    assert message["to"] == "new@erclair.test"
    # Somebody else may receive it: nothing in it was typed by the person asking.
    assert photographer.name not in str(message) and photographer.login not in str(message)

    token = token_in(message)
    assert app.test_client().get(f"{URL}/{token}").json == {"email": "new@erclair.test"}
    assert current(photographer) == photographer.email  # opening the page is not confirming
    assert confirm(app, token).status_code == 200
    assert current(photographer) == "new@erclair.test"
    assert confirm(app, token).json["error"] == "invalid_email_change"  # once

    events = admin.get("/api/admin/audit").json["events"]
    assert [e["action"] for e in events if "email_change" in e["action"]] == [
        "user.email_changed",
        "user.email_change_requested",
    ]
    assert "new@erclair.test" not in str(events)


def test_only_a_hash_of_the_token_is_stored(outbox, photographer):
    put(photographer.client, "new@erclair.test")
    token = token_in(outbox.sent[0])
    with session_scope() as db:
        row = db.execute(text("SELECT * FROM email_changes")).mappings().one()
    assert row["token_hash"] == hashlib.sha256(token.encode()).hexdigest() and token not in str(dict(row))


def test_unknown_and_expired_links_are_the_same_404(app, outbox, photographer):
    put(photographer.client, "new@erclair.test")
    token = token_in(outbox.sent[0])
    with session_scope() as db:
        db.execute(text("UPDATE email_changes SET expires_at = now() - interval '1 second'"))
    for t in (token, "unknown", "x" * 500):
        for r in (app.test_client().get(f"{URL}/{t}"), confirm(app, t)):
            assert (r.status_code, r.json["error"]) == (404, "invalid_email_change")
    assert current(photographer) == photographer.email


def test_the_last_request_is_the_one_that_counts(app, outbox, photographer):
    put(photographer.client, "first@erclair.test")
    put(photographer.client, "second@erclair.test")
    first, second = (token_in(m) for m in outbox.sent)
    assert confirm(app, first).status_code == 404
    assert confirm(app, second).status_code == 200
    assert current(photographer) == "second@erclair.test"


def test_removing_the_address_needs_no_link_and_drops_the_one_sent(app, outbox, photographer):
    put(photographer.client, "new@erclair.test")
    r = put(photographer.client, "")
    assert r.status_code == 200 and r.json["user"]["email"] is None
    assert confirm(app, token_in(outbox.sent[0])).status_code == 404


def test_saving_the_current_address_again_drops_the_request(app, outbox, photographer):
    """How a mistyped address is undone: whoever received the link must not get the account."""
    put(photographer.client, "mistyped@erclair.test")
    r = put(photographer.client, photographer.email)
    assert r.status_code == 200 and r.json["pending"] is False
    token = token_in(outbox.sent[0])
    assert app.test_client().get(f"{URL}/{token}").status_code == confirm(app, token).status_code == 404
    assert current(photographer) == photographer.email and count("email_changes") == 0


def test_an_account_without_address_can_drop_its_request(app, outbox, photographer):
    put(photographer.client, "")
    put(photographer.client, "mistyped@erclair.test")
    assert put(photographer.client, "").json["pending"] is False
    assert confirm(app, token_in(outbox.sent[0])).status_code == 404
    assert current(photographer) is None


def test_a_request_that_sends_nothing_still_drops_the_one_before(app, outbox, photographer):
    """The right address, a mistyped one, the right one again: its mailbox was just written to, so nothing is sent,
    but the answer says it is the one waiting. Whoever received the mistyped one's link must not get the account."""
    for email in ("right@erclair.test", "mistyped@erclair.test", "right@erclair.test"):
        assert put(photographer.client, email).status_code == 202
    assert [m["to"] for m in outbox.sent] == ["right@erclair.test", "mistyped@erclair.test"]
    for token in map(token_in, outbox.sent):
        assert app.test_client().get(f"{URL}/{token}").status_code == confirm(app, token).status_code == 404
    assert current(photographer) == photographer.email and count("email_changes") == 0


def test_asking_again_for_the_same_address_keeps_its_link(app, outbox, photographer):
    """Too soon for a second message: the first one still works."""
    for _ in range(2):
        assert put(photographer.client, "new@erclair.test").status_code == 202
    [message] = outbox.sent
    assert confirm(app, token_in(message)).status_code == 200
    assert current(photographer) == "new@erclair.test"


def test_a_new_password_drops_the_request(app, admin, outbox, photographer, login):
    """Whoever asked may have been using somebody else's session."""
    put(photographer.client, "intruder@erclair.test")
    r = photographer.client.post(
        "/api/auth/password",
        json={"current_password": photographer.web_password, "new_password": "a brand new password"},
    )
    assert r.status_code < 300, r.json
    assert confirm(app, token_in(outbox.sent[0])).status_code == 404 and count("email_changes") == 0


def test_a_suspended_account_cannot_confirm(app, admin, outbox, photographer):
    put(photographer.client, "new@erclair.test")
    token = token_in(outbox.sent[0])
    r = admin.patch(f"/api/admin/users/{photographer.id}", json={"disabled": True})
    assert r.status_code == 200, r.json
    assert app.test_client().get(f"{URL}/{token}").status_code == confirm(app, token).status_code == 404
    admin.patch(f"/api/admin/users/{photographer.id}", json={"disabled": False})
    assert confirm(app, token).status_code == 200


def test_an_address_taken_since_is_refused_without_using_the_link_up(
    app, admin, outbox, photographer, make_photographer
):
    put(photographer.client, "new@erclair.test")
    other = make_photographer(email="new@erclair.test")
    token = token_in(outbox.sent[0])
    r = confirm(app, token)
    assert (r.status_code, r.json["error"]) == (409, "email_taken")
    assert admin.delete(f"/api/admin/users/{other.id}").status_code < 300
    assert confirm(app, token).status_code == 200


# -- somebody else's mailbox -------------------------------------------------------------------


def test_the_answer_never_tells_who_has_an_account(outbox, photographer, make_photographer):
    other = make_photographer()
    free, taken = put(photographer.client, "free@erclair.test"), put(photographer.client, other.email)
    assert (free.status_code, free.json) == (taken.status_code, taken.json)
    assert [m["to"] for m in outbox.sent] == ["free@erclair.test"]


def test_an_unconfirmed_address_gets_nothing_else_and_can_still_sign_up(app, admin, outbox, photographer):
    """What an account could do to a stranger's mailbox when it was stored at once."""
    configure(admin, signup_enabled="true")
    put(photographer.client, "stranger@erclair.test")
    outbox.sent.clear()
    app.test_client().post("/api/public/password-reset", json={"identifier": "stranger@erclair.test"})
    assert outbox.sent == []
    app.test_client().post("/api/public/password-reset", json={"identifier": photographer.login})
    photographer.client.post("/api/me/mfa/email", json={"password": photographer.web_password})
    assert [m["to"] for m in outbox.sent] == [photographer.email] * 2
    ask(app, "stranger@erclair.test")
    assert outbox.sent[-1]["to"] == "stranger@erclair.test" and "/signup/" in outbox.sent[-1]["body"]


def test_a_mailbox_gets_few_messages_whoever_asks(outbox, make_photographer):
    people = [make_photographer() for _ in range(5)]
    answers = []
    for person in people:
        answers.append(put(person.client, f"stranger+{person.login}@erclair.test"))
        age(timedelta(minutes=11))
    assert len(outbox.sent) == 3 and {r.status_code for r in answers} == {202}  # the answer does not tell


def test_an_account_asks_a_few_times_a_day(outbox, photographer):
    for n in range(5):
        assert put(photographer.client, f"s{n}@erclair.test").status_code == 202
    r = put(photographer.client, "s5@erclair.test")
    assert (r.status_code, r.json["error"], r.json["field"]) == (429, "email_change_limit", "email")
    assert len(outbox.sent) == 5
    age(timedelta(days=1))
    assert put(photographer.client, "s5@erclair.test").status_code == 202


def test_sign_ups_and_new_addresses_share_one_daily_limit(app, admin, outbox, photographer):
    configure(admin, signup_enabled="true", signup_daily_emails=2)
    limited = sample("erclair_api_mail_limited_total", kind="email_change", limit="signups")
    assert put(photographer.client, "a@erclair.test").status_code == 202
    assert ask(app, "b@erclair.test").status_code == 202
    assert ask(app, "c@erclair.test").json["error"] == "signup_daily_limit"
    assert put(photographer.client, "d@erclair.test").json["error"] == "email_change_limit"
    assert sample("erclair_api_mail_limited_total", kind="email_change", limit="signups") == limited + 1
    assert admin.get("/api/admin/settings").json["signup"]["emails_today"] == 2


def _ask_for_resets(app, photographer, times):
    for _ in range(times):
        app.test_client().post("/api/public/password-reset", json={"identifier": photographer.login})
        with session_scope() as db:  # past the pace of auth/password_resets.py
            db.execute(text("UPDATE password_resets SET created_at = created_at - interval '2 hours'"))


def test_password_resets_have_a_daily_limit_per_account(app, outbox, photographer):
    _ask_for_resets(app, photographer, 12)
    assert len(outbox.sent) == 10


def test_password_resets_have_a_daily_limit_per_mailbox(app, outbox, make_photographer):
    """Several accounts on the aliases of one mailbox."""
    for n in range(3):
        _ask_for_resets(app, make_photographer(email=f"team+{n}@erclair.test"), 9)
    assert len(outbox.sent) == 20


def test_expired_requests_are_deleted(app, outbox, photographer, monkeypatch):
    from erclair_api.accounts import housekeeping

    put(photographer.client, "new@erclair.test")
    with session_scope() as db:
        db.execute(text("UPDATE email_changes SET expires_at = now() - interval '1 second'"))
    monkeypatch.setattr(housekeeping, "_last", float("-inf"))
    app.test_client().get("/api/health")
    assert count("email_changes") == 0
