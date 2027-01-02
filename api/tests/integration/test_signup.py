"""Open sign-up: off by default, a confirmed address before any account, and a bound on the e-mails it sends."""

import dataclasses
import hashlib
import re
import threading
from datetime import timedelta
from typing import get_args

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from erclair_api.accounts import email_changes, housekeeping, signups
from erclair_api.auth import password_resets
from erclair_api.auth.mfa import email_code
from erclair_api.db import session_scope
from erclair_api.mail import limits, transport
from erclair_api.security.proxies import parse_networks

from .test_metrics import sample
from .test_password_reset import Outbox

URL = "/api/public/signup"
MAIL = {
    "public_url": "https://photos.example.test",
    "mail_provider": "smtp",
    "mail_from": "erclair <noreply@example.test>",
    "smtp_host": "smtp.example.test",
}


@pytest.fixture(autouse=True)
def unset_env(monkeypatch):
    for name in (
        "API_MAIL_PROVIDER",
        "API_MAIL_FROM",
        "API_SMTP_HOST",
        "API_PUBLIC_URL",
        "API_LOCALE",
        "API_SIGNUP_ENABLED",
        "API_SIGNUP_DAILY_EMAILS",
        "API_SIGNUP_MAX_ACCOUNTS",
        "API_MAIL_DAILY_LIMIT",
    ):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def outbox(monkeypatch, admin) -> Outbox:
    """Sign-up open, e-mail set up, and messages kept here instead of sent (inline, so a test can read them)."""
    box = Outbox()
    monkeypatch.setattr(transport, "send", box)
    monkeypatch.setattr(signups, "_run_in_background", lambda job: job())
    configure(admin, signup_enabled="true", **MAIL)
    return box


@pytest.fixture
def behind_proxy(app, monkeypatch):
    """The API trusts the web app's address: visitors are told apart by X-Forwarded-For."""
    cfg = dataclasses.replace(app.config["CFG"], trusted_proxies=parse_networks("127.0.0.1"))
    monkeypatch.setitem(app.config, "CFG", cfg)


def configure(admin, **values):
    r = admin.put("/api/admin/settings", json=values)
    assert r.status_code == 200, r.json


def ask(app, email, ip=None):
    headers = {"X-Forwarded-For": ip} if ip else {}
    return app.test_client().post(URL, json={"email": email}, headers=headers)


def token_in(message) -> str:
    return re.search(r"/signup/([\w-]+)", message["body"]).group(1)


def accept(client, token, **body):
    payload = {"name": "New Person", "login": "newcomer", "password": "a long password", **body}
    return client.post(f"{URL}/{token}/accept", json=payload)


def age(by: timedelta):
    """Make every counted e-mail older."""
    with session_scope() as db:
        db.execute(text("UPDATE mail_requests SET at = at - :d"), {"d": by})


def count(table: str) -> int:
    with session_scope() as db:
        return db.execute(text(f"SELECT count(*) FROM {table}")).scalar_one()


# -- open or closed -------------------------------------------------------------------------


def test_closed_by_default(app, admin, monkeypatch):
    box = Outbox()
    monkeypatch.setattr(transport, "send", box)
    configure(admin, **MAIL)
    assert app.test_client().get("/api/public/instance").json["signup"] is False
    r = ask(app, "new@erclair.test")
    assert (r.status_code, r.json["error"]) == (403, "signup_closed")
    assert box.sent == [] and count("signups") == count("mail_requests") == 0


def test_closed_until_e_mail_is_set_up(app, admin):
    configure(admin, signup_enabled="true")
    assert app.test_client().get("/api/public/instance").json["signup"] is False
    assert ask(app, "new@erclair.test").status_code == 403
    assert admin.get("/api/admin/settings").json["signup"]["blocker"] == "mail"


def test_the_environment_opens_it_and_locks_the_setting(app, admin, outbox, monkeypatch):
    configure(admin, signup_enabled="false")
    assert ask(app, "new@erclair.test").status_code == 403
    monkeypatch.setenv("API_SIGNUP_ENABLED", "true")
    assert app.test_client().get("/api/public/instance").json["signup"] is True
    assert ask(app, "new@erclair.test").status_code == 202
    r = admin.put("/api/admin/settings", json={"signup_enabled": "false"})
    assert (r.status_code, r.json["error"]) == (409, "setting_locked")


def test_closed_once_there_are_enough_photographers(app, admin, outbox, make_photographer):
    ask(app, "early@erclair.test")
    make_photographer()
    configure(admin, signup_max_accounts=1)
    assert app.test_client().get("/api/public/instance").json["signup"] is False
    assert ask(app, "late@erclair.test").json["error"] == "signup_closed"
    # A link sent before does not get around it, and works again when there is room.
    token = token_in(outbox.sent[0])
    r = accept(app.test_client(), token)
    assert (r.status_code, r.json["error"]) == (403, "signup_closed")
    configure(admin, signup_max_accounts=2)
    assert accept(app.test_client(), token).status_code == 201


def test_turning_it_off_closes_the_links_already_sent(app, admin, outbox):
    ask(app, "new@erclair.test")
    token = token_in(outbox.sent[0])
    configure(admin, signup_enabled="false")
    assert app.test_client().get(f"{URL}/{token}").status_code == 404
    assert accept(app.test_client(), token).status_code == 404


# -- from the address to the account --------------------------------------------------------


def test_signing_up(app, outbox, sftpgo):
    assert ask(app, " New@Erclair.test ").status_code == 202
    [message] = outbox.sent
    assert message["to"] == "new@erclair.test"
    assert "https://photos.example.test/signup/" in message["body"] and "/signup/" in message["html"]
    assert count("users") == 1 and sftpgo.users == {}  # the admin: nothing exists before the link is followed

    token, client = token_in(message), app.test_client()
    for _ in range(2):  # opening the link, as mail scanners do, uses nothing up
        assert client.get(f"{URL}/{token}").json == {"email": "new@erclair.test"}
    r = accept(client, token)
    assert r.status_code == 201, r.json
    assert (r.json["user"]["login"], r.json["user"]["role"]) == ("newcomer", "photographer")
    assert r.json["user"]["email"] == "new@erclair.test"
    assert sftpgo.users["newcomer"]["password"] == r.json["credentials"]["ftp_password"]
    assert client.get("/api/auth/me").json["user"]["login"] == "newcomer"  # signed in
    assert count("signups") == 0


def test_only_a_hash_of_the_token_is_stored(app, outbox):
    ask(app, "new@erclair.test")
    token = token_in(outbox.sent[0])
    with session_scope() as db:
        stored = db.execute(text("SELECT token_hash FROM signups")).scalar_one()
    assert stored == hashlib.sha256(token.encode()).hexdigest() != token


def test_the_link_works_once(app, outbox):
    ask(app, "new@erclair.test")
    token = token_in(outbox.sent[0])
    assert accept(app.test_client(), token).status_code == 201
    again = accept(app.test_client(), token, login="another")
    assert (again.status_code, again.json["error"]) == (404, "invalid_signup")


def test_unknown_and_expired_links_are_the_same_404(app, outbox):
    ask(app, "new@erclair.test")
    token = token_in(outbox.sent[0])
    with session_scope() as db:
        db.execute(text("UPDATE signups SET expires_at = now() - interval '1 second'"))
    answers = [app.test_client().get(f"{URL}/{t}") for t in (token, "nope", "a" * 500)]
    assert {(r.status_code, r.get_data()) for r in answers} == {(404, answers[0].get_data())}
    assert accept(app.test_client(), token).status_code == 404


def test_a_refused_form_does_not_burn_the_link(app, outbox, photographer, sftpgo):
    ask(app, "new@erclair.test")
    token = token_in(outbox.sent[0])
    for body, error in (
        ({"login": photographer.login}, "login_taken"),
        ({"login": "No Spaces"}, "invalid_login"),
        ({"login": "Support"}, "login_reserved"),
        ({"password": "short"}, "invalid_input"),
        ({"password": photographer.ftp_password}, "password_reserved"),
    ):
        r = accept(app.test_client(), token, **body)
        assert (r.status_code in (400, 409), r.json["error"]) == (True, error)
    assert list(sftpgo.users) == [photographer.login]
    assert accept(app.test_client(), token).status_code == 201


def test_asking_again_keeps_the_first_link(app, outbox):
    """Otherwise anybody could cancel somebody else's sign-up. The account closes every link of the address."""
    ask(app, "new@erclair.test")
    age(timedelta(minutes=11))
    ask(app, "new@erclair.test")
    first, second = (token_in(m) for m in outbox.sent)
    assert app.test_client().get(f"{URL}/{first}").status_code == 200
    assert accept(app.test_client(), first).status_code == 201
    assert app.test_client().get(f"{URL}/{second}").status_code == 404


def test_an_expired_address_is_not_kept(app, outbox):
    ask(app, "forgotten@erclair.test")
    with session_scope() as db:
        db.execute(text("UPDATE signups SET expires_at = now() - interval '1 second'"))
    assert app.test_cli_runner().invoke(args=["seed"]).exit_code == 0
    assert count("signups") == 0


# -- who has an account stays private -------------------------------------------------------


def test_an_address_with_an_account_gets_the_same_answer_and_no_mail(app, outbox, photographer):
    taken, free = ask(app, photographer.email.upper()), ask(app, "new@erclair.test")
    assert (
        (taken.status_code, taken.get_data())
        == (free.status_code, free.get_data())
        == (202, b'{"ok":true}\n')
    )
    assert [m["to"] for m in outbox.sent] == ["new@erclair.test"]


def test_the_limits_do_not_tell_either(app, outbox, photographer, behind_proxy, admin):
    """A request for a registered address uses up the same shares as any other."""
    configure(admin, signup_daily_emails=2)
    ask(app, photographer.email, ip="203.0.113.1")
    ask(app, "new@erclair.test", ip="203.0.113.2")
    assert ask(app, "other@erclair.test", ip="203.0.113.3").json["error"] == "signup_daily_limit"


@pytest.mark.parametrize(
    "email",
    ["", "nobody", "a@b", "a@x.test,b@y.test", "a@x.test;b@y.test", "A <a@x.test>", "a\0@x.test", "a@b@c.d"],
)
def test_one_plain_address_only(app, outbox, email):
    r = ask(app, email)
    assert (r.status_code, r.json["error"], r.json["field"]) == (400, "invalid_input", "email")
    assert outbox.sent == [] and count("mail_requests") == 0


def test_writes_need_json(app, outbox):
    assert app.test_client().post(URL, data={"email": "new@erclair.test"}).status_code == 415


# -- limits ---------------------------------------------------------------------------------


def test_a_mailbox_gets_few_messages(app, outbox):
    """One every ten minutes and three a day, aliases included; the answer never says it was dropped."""
    for alias in ("me@erclair.test", "me+1@erclair.test", "ME+2@erclair.test"):
        assert ask(app, alias).status_code == 202
    assert len(outbox.sent) == 1
    for _ in range(4):
        age(timedelta(minutes=11))
        assert ask(app, "me@erclair.test").status_code == 202
    assert len(outbox.sent) == 3
    age(timedelta(hours=24))
    ask(app, "me@erclair.test")
    assert len(outbox.sent) == 4


def test_a_visitor_asks_a_few_times_an_hour(app, outbox, behind_proxy):
    for n in range(5):
        assert ask(app, f"p{n}@erclair.test", ip="203.0.113.7").status_code == 202
    r = ask(app, "p5@erclair.test", ip="203.0.113.7")
    assert (r.status_code, r.json["error"]) == (429, "signup_too_many")
    assert ask(app, "p6@erclair.test", ip="203.0.113.8").status_code == 202  # somebody else
    for _ in range(2):  # an hour later: five more, then no more that day
        age(timedelta(hours=1, minutes=1))
        answers = [ask(app, f"q{_}{n}@erclair.test", ip="203.0.113.7").status_code for n in range(6)]
    assert set(answers) == {429}
    assert len(outbox.sent) == 11


def test_requests_dropped_in_silence_count_for_the_visitor(app, outbox, behind_proxy):
    answers = [ask(app, "same@erclair.test", ip="203.0.113.7").status_code for _ in range(6)]
    assert answers == [202] * 5 + [429] and len(outbox.sent) == 1


def test_an_ipv6_visitor_is_a_whole_64(app, outbox, behind_proxy):
    answers = [ask(app, f"p{n}@erclair.test", ip=f"2001:db8:0:1::{n + 1}").status_code for n in range(6)]
    assert answers == [202] * 5 + [429]
    assert ask(app, "q@erclair.test", ip="2001:db8:0:2::1").status_code == 202


def test_visitors_are_not_counted_when_they_cannot_be_told_apart(app, admin, outbox):
    """Without trusted proxies everybody has the web app's address: a limit would close sign-up for all."""
    for n in range(7):
        assert ask(app, f"p{n}@erclair.test", ip="203.0.113.7").status_code == 202
    assert admin.get("/api/admin/settings").json["signup"]["limits_visitors"] is False


def test_sign_ups_have_a_daily_limit(app, admin, outbox):
    configure(admin, signup_daily_emails=2)
    for n in range(2):
        assert ask(app, f"p{n}@erclair.test").status_code == 202
    r = ask(app, "p2@erclair.test")
    assert (r.status_code, r.json["error"]) == (429, "signup_daily_limit")
    assert len(outbox.sent) == 2
    s = admin.get("/api/admin/settings").json["signup"]
    assert s == {
        "blocker": None,
        "accounts": 0,
        "emails_today": 2,
        "all_emails_today": 2,
        "limits_visitors": False,
    }
    age(timedelta(hours=24))
    assert ask(app, "p2@erclair.test").status_code == 202
    assert count("mail_requests") == 1  # what is older than a day is gone


def test_a_failed_delivery_counts_and_answers_the_same(app, admin, outbox):
    outbox.fail = True
    configure(admin, signup_daily_emails=1)
    assert ask(app, "p0@erclair.test").status_code == 202
    assert ask(app, "p1@erclair.test").status_code == 429


def test_the_limit_holds_when_requests_race(app, admin, outbox):
    configure(admin, signup_daily_emails=3)
    answers = []
    threads = [
        threading.Thread(target=lambda n=n: answers.append(ask(app, f"p{n}@erclair.test").status_code))
        for n in range(8)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(answers) == [202] * 3 + [429] * 5 and len(outbox.sent) == 3


def test_the_instance_limit_covers_every_e_mail_a_visitor_triggers(app, admin, outbox, photographer):
    configure(admin, mail_daily_limit=2)
    for n in range(2):
        assert ask(app, f"p{n}@erclair.test").status_code == 202
    assert ask(app, "p2@erclair.test").json["error"] == "signup_daily_limit"
    reset = app.test_client().post("/api/public/password-reset", json={"identifier": photographer.login})
    assert reset.status_code == 202 and count("password_resets") == 0  # silent, as always
    # What the admin sends is not limited.
    r = admin.post("/api/admin/invitations", json={"email": "guest@erclair.test"})
    assert r.json["email"]["status"] == "sent"


def test_nothing_readable_is_kept_about_who_asked(app, outbox, behind_proxy):
    ask(app, "someone@erclair.test", ip="203.0.113.7")
    with session_scope() as db:
        row = db.execute(text("SELECT * FROM mail_requests")).mappings().one()
    assert len(row["mailbox"]) == len(row["client"]) == 64
    assert "someone" not in str(dict(row)) and "203.0.113.7" not in str(dict(row))


# -- in the background ----------------------------------------------------------------------


@pytest.mark.parametrize("what", ["signup", "email_change", "reset", "code"])
def test_the_message_really_leaves_from_its_thread(app, admin, photographer, monkeypatch, what):
    """Nothing patched but the SMTP connection: the thread that sends has no Flask context to read settings from."""
    sent, done = [], threading.Event()

    def smtp(message, cfg):
        sent.append((message["To"], cfg.smtp_host))
        done.set()

    monkeypatch.setattr(transport, "_send_smtp", smtp)
    configure(admin, signup_enabled="true", **MAIL)
    if what == "signup":
        to, r = "new@erclair.test", ask(app, "new@erclair.test")
    elif what == "email_change":
        to, r = (
            "moved@erclair.test",
            photographer.client.put("/api/me/email", json={"email": "moved@erclair.test"}),
        )
    elif what == "reset":
        to = photographer.email
        r = app.test_client().post("/api/public/password-reset", json={"identifier": photographer.login})
    else:
        to = photographer.email
        r = photographer.client.post("/api/me/mfa/email", json={"password": photographer.web_password})
    assert r.status_code < 300, r.json
    assert done.wait(5), "nothing was sent"
    assert sent == [(to, "smtp.example.test")]


# -- observability --------------------------------------------------------------------------


def test_logs_hold_no_personal_data(app, admin, outbox, photographer, caplog, monkeypatch):
    """Nobody's name or address, whatever goes wrong: a refused message, a limit, a sign-in with one's address."""
    caplog.set_level("DEBUG")
    monkeypatch.setattr(password_resets, "_run_in_background", lambda job: job())
    monkeypatch.setattr(email_code, "_run_in_background", lambda job: job())
    monkeypatch.setattr(email_changes, "_run_in_background", lambda job: job())
    outbox.fail = True
    ask(app, "jane.doe@erclair.test")
    app.test_client().post("/api/public/password-reset", json={"identifier": photographer.email})
    photographer.client.post("/api/me/mfa/email", json={"password": photographer.web_password})
    photographer.client.put("/api/me/email", json={"email": "jane.moved@erclair.test"})
    configure(admin, signup_daily_emails=1)
    ask(app, "jane.doe@erclair.test")
    app.test_client().post("/api/auth/login", json={"login": "jane.doe@erclair.test", "password": "x"})

    messages = [r.getMessage() for r in caplog.records if r.name.startswith("erclair")]
    assert len([m for m in messages if "not sent" in m]) == 5, messages
    events = str(admin.get("/api/admin/audit").json["events"])  # the same lines go to stdout
    assert "j***@erclair.test" in events
    for personal in ("jane.doe", photographer.email, photographer.name):
        assert personal not in caplog.text and personal not in events


def test_a_failed_statement_is_logged_without_its_values(app):
    with pytest.raises(DBAPIError) as e, session_scope() as db:
        db.execute(text("SELECT * FROM nowhere WHERE email = :email"), {"email": "jane.doe@erclair.test"})
    assert "jane.doe" not in str(e.value)


def test_a_conflict_is_logged_without_the_values_it_quotes(
    app, admin, photographer, make_photographer, caplog, monkeypatch
):
    """Two people take one address at the same time: the check finds nothing, the database refuses."""
    other = make_photographer()
    monkeypatch.setattr("sqlalchemy.orm.Session.scalar", lambda self, query, *a, **k: None)
    r = other.client.put("/api/me/email", json={"email": photographer.email})
    monkeypatch.undo()
    assert (r.status_code, r.json["error"]) == (409, "conflict")
    assert "ix_users_email" in caplog.text and photographer.email not in caplog.text


def test_two_links_of_one_address_make_one_account(app, outbox, sftpgo, monkeypatch):
    """Both checks pass before either account is written: the database decides, and nothing is left behind."""
    ask(app, "new@erclair.test")
    age(timedelta(minutes=11))
    ask(app, "new@erclair.test")
    first, second = (token_in(m) for m in outbox.sent)
    create, raced = sftpgo.create_user, []

    def create_user(username, *args):
        if username == "first":
            raced.append(accept(app.test_client(), second, login="second").status_code)
        return create(username, *args)

    monkeypatch.setattr(sftpgo, "create_user", create_user)
    r = accept(app.test_client(), first, login="first")
    assert raced == [201]
    assert (r.status_code, r.json["error"]) == (409, "email_taken")
    assert list(sftpgo.users) == ["second"]


def test_the_number_of_accounts_holds_when_sign_ups_race(app, admin, outbox, sftpgo, monkeypatch):
    """Everybody passes the first check; the count made as each account is written decides."""
    for n in range(4):
        ask(app, f"p{n}@erclair.test")
    configure(admin, signup_max_accounts=1)
    monkeypatch.setattr(signups, "_full", lambda: False)
    answers, together = [], threading.Barrier(4)

    def run(n, token):
        together.wait()
        answers.append(accept(app.test_client(), token, login=f"racer{n}").status_code)

    threads = [
        threading.Thread(target=run, args=(n, token_in(message))) for n, message in enumerate(outbox.sent)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(answers) == [201, 403, 403, 403]
    assert len(sftpgo.users) == 1  # no FTP account left behind
    with session_scope() as db:  # and the links of the others still work, should a place come free
        assert db.execute(text("SELECT count(*) FROM signups WHERE used_at IS NULL")).scalar_one() == 3


def test_expired_addresses_go_without_anybody_signing_up(app, admin, outbox, monkeypatch):
    """On a quiet instance, even closed since: any request is enough, the health probe included."""
    ask(app, "new@erclair.test")
    configure(admin, signup_enabled="false")
    with session_scope() as db:
        db.execute(text("UPDATE signups SET expires_at = now() - interval '1 second'"))
    age(timedelta(days=1))
    monkeypatch.setattr(housekeeping, "_last", float("-inf"))
    assert app.test_client().get("/api/health").status_code == 200
    assert count("signups") == count("mail_requests") == 0


def test_cleaning_up_never_fails_a_request(app, monkeypatch, caplog):
    def broken():
        raise RuntimeError("someone@erclair.test")

    monkeypatch.setattr(housekeeping, "_last", float("-inf"))
    monkeypatch.setattr(housekeeping, "purge_expired", broken)
    assert app.test_client().get("/api/health").status_code == 200
    assert "RuntimeError" in caplog.text and "someone@" not in caplog.text
    caplog.clear()
    app.test_client().get("/api/health")  # not tried again before an hour
    assert caplog.text == ""


def test_audit_and_metrics(app, admin, outbox):
    steps = ("requested", "sent", "completed", "invalid")
    before = {s: sample("erclair_api_signups_total", step=s) for s in steps}
    limited = sample("erclair_api_mail_limited_total", kind="signup", limit="mailbox")
    ask(app, "new@erclair.test")
    token = token_in(outbox.sent[0])
    accept(app.test_client(), token)
    app.test_client().get(f"{URL}/{token}")
    for step in steps:
        assert sample("erclair_api_signups_total", step=step) == before[step] + 1
    ask(app, "new@erclair.test")
    assert sample("erclair_api_mail_limited_total", kind="signup", limit="mailbox") == limited + 1

    events = admin.get("/api/admin/audit").json["events"]
    mine = {e["action"]: e for e in events if e["action"].startswith("signup.")}
    assert set(mine) == {"signup.requested", "signup.completed"}
    assert mine["signup.completed"]["actor_login"] == "newcomer"
    assert "new@erclair.test" not in str(events)


def test_limits_cover_every_kind():
    assert (
        set(limits.RULES)
        == set(get_args(limits.Kind))
        == set(get_args(transport.Kind)) - {"invitation", "test"}
    )
