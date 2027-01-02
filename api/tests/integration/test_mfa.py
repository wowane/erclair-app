"""Second factors: authenticator app, passkeys, e-mailed codes, recovery codes, and the requirement to have one."""

import re
import types
from datetime import timedelta

import pytest
from authenticator import Authenticator
from sqlalchemy import text

from erclair_api.accounts import email_changes
from erclair_api.auth import mfa
from erclair_api.auth.mfa import email_code, passkeys
from erclair_api.db import session_scope
from erclair_api.mail import transport
from erclair_api.security import totp

from .test_metrics import sample
from .test_password_reset import Outbox, change_address

PUBLIC_URL = "https://photos.example.test"
ME = "/api/me/mfa"


@pytest.fixture(autouse=True)
def unset_env(monkeypatch):
    for name in (
        "API_MAIL_PROVIDER",
        "API_MAIL_FROM",
        "API_SMTP_HOST",
        "API_PUBLIC_URL",
        "API_LOCALE",
        "API_REQUIRE_2FA",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(email_code, "_run_in_background", lambda job: job())
    monkeypatch.setattr(email_changes, "_run_in_background", lambda job: job())


@pytest.fixture(autouse=True)
def public_url(admin):
    r = admin.put("/api/admin/settings", json={"public_url": PUBLIC_URL})
    assert r.status_code == 200, r.json


@pytest.fixture
def outbox(monkeypatch, admin) -> Outbox:
    box = Outbox()
    monkeypatch.setattr(transport, "send", box)
    r = admin.put(
        "/api/admin/settings",
        json={
            "mail_provider": "smtp",
            "mail_from": "erclair <noreply@example.test>",
            "smtp_host": "smtp.example.test",
        },
    )
    assert r.status_code == 200, r.json
    return box


@pytest.fixture
def clock(monkeypatch):
    """The authenticator app's clock: tests move it, so every code is a new one."""
    now = [1_800_000_000.0]
    monkeypatch.setattr(totp, "time", types.SimpleNamespace(time=lambda: now[0]))

    def advance(steps: int = 1):
        now[0] += steps * totp.PERIOD

    return advance


def code_for(secret: str) -> str:
    return totp._code(secret, totp.current_step())


def sign_in(app, who):
    client = app.test_client()
    r = client.post("/api/auth/login", json={"login": who.login, "password": who.web_password})
    return client, r


def enrol_totp(client, who, clock) -> tuple[str, list[str]]:
    r = client.post(f"{ME}/totp", json={"password": who.web_password})
    assert r.status_code == 200, r.json
    secret = r.json["secret"]
    clock()
    r = client.post(f"{ME}/totp/confirm", json={"code": code_for(secret)})
    assert r.status_code == 200, r.json
    return secret, r.json["recovery_codes"]


def answer(client, token, **body):
    return client.post("/api/auth/mfa/verify", json={"mfa_token": token, **body})


# -- authenticator app ----------------------------------------------------------------------


def test_status_of_an_account_without_a_second_factor(photographer):
    s = photographer.client.get(ME).json
    assert (s["enabled"], s["required"], s["totp"], s["passkeys"], s["recovery_remaining"]) == (
        False,
        False,
        False,
        [],
        0,
    )
    assert s["passkeys_available"] and s["email"] == {
        "enabled": False,
        "address": photographer.email,
        "available": False,
    }


def test_setting_up_an_authenticator_app_changes_how_signing_in_works(app, photographer, clock):
    secret, recovery = enrol_totp(photographer.client, photographer, clock)
    assert len(recovery) == mfa.RECOVERY_COUNT and re.fullmatch(r"[a-z2-9]{5}-[a-z2-9]{5}", recovery[0])
    assert photographer.client.get(ME).json["recovery_remaining"] == mfa.RECOVERY_COUNT

    client, r = sign_in(app, photographer)
    assert r.status_code == 200 and r.json["mfa_required"] is True
    assert r.json["methods"] == ["totp", "recovery"] and r.json["passkey_options"] is None
    assert "user" not in r.json and "Set-Cookie" not in r.headers  # nothing is open yet
    assert client.get("/api/auth/me").status_code == 401

    clock()
    r = answer(client, r.json["mfa_token"], method="totp", code=code_for(secret))
    assert r.status_code == 200 and r.json["user"]["login"] == photographer.login
    assert client.get("/api/auth/me").status_code == 200


def test_a_totp_code_works_once(app, photographer, clock):
    secret, _ = enrol_totp(photographer.client, photographer, clock)
    clock()
    code = code_for(secret)
    first = sign_in(app, photographer)[1].json["mfa_token"]
    second = sign_in(app, photographer)[1].json["mfa_token"]
    assert answer(app.test_client(), first, method="totp", code=code).status_code == 200
    r = answer(app.test_client(), second, method="totp", code=code)
    assert (r.status_code, r.json["error"]) == (401, "invalid_mfa_code")


def test_wrong_answers_lock_the_account_for_a_while(app, photographer, clock):
    secret, _ = enrol_totp(photographer.client, photographer, clock)
    token = sign_in(app, photographer)[1].json["mfa_token"]
    for _ in range(mfa.MAX_FAILURES - 1):
        r = answer(app.test_client(), token, method="totp", code="000000")
        assert (r.status_code, r.json["error"]) == (401, "invalid_mfa_code")
    r = answer(app.test_client(), token, method="totp", code="000000")
    assert (r.status_code, r.json["error"]) == (429, "mfa_locked")
    # the right code no longer helps, and a fresh token (the password is known) does not either
    clock()
    fresh = sign_in(app, photographer)[1].json["mfa_token"]
    r = answer(app.test_client(), fresh, method="totp", code=code_for(secret))
    assert (r.status_code, r.json["error"]) == (429, "mfa_locked")
    with session_scope() as db:
        db.execute(text("UPDATE users SET mfa_locked_until = now() - interval '1 second'"))
    assert answer(app.test_client(), fresh, method="totp", code=code_for(secret)).status_code == 200


def test_a_right_answer_resets_the_failure_count(app, photographer, clock):
    secret, _ = enrol_totp(photographer.client, photographer, clock)
    token = sign_in(app, photographer)[1].json["mfa_token"]
    for _ in range(mfa.MAX_FAILURES - 1):
        answer(app.test_client(), token, method="totp", code="000000")
    clock()
    assert answer(app.test_client(), token, method="totp", code=code_for(secret)).status_code == 200
    with session_scope() as db:
        assert (
            db.execute(
                text("SELECT mfa_failures FROM users WHERE login = :l"), {"l": photographer.login}
            ).scalar_one()
            == 0
        )


def test_the_challenge_is_single_use_and_expires(app, photographer, clock):
    secret, _ = enrol_totp(photographer.client, photographer, clock)
    token = sign_in(app, photographer)[1].json["mfa_token"]
    clock()
    assert answer(app.test_client(), token, method="totp", code=code_for(secret)).status_code == 200
    clock()
    r = answer(app.test_client(), token, method="totp", code=code_for(secret))
    assert (r.status_code, r.json["error"]) == (401, "mfa_expired")
    token = sign_in(app, photographer)[1].json["mfa_token"]
    with session_scope() as db:
        db.execute(text("UPDATE mfa_challenges SET expires_at = now() - interval '1 second'"))
    r = answer(app.test_client(), token, method="totp", code=code_for(secret))
    assert (r.status_code, r.json["error"]) == (401, "mfa_expired")
    assert (
        answer(app.test_client(), "never-issued", method="totp", code="123456").json["error"] == "mfa_expired"
    )


def test_a_wrong_password_never_reveals_the_second_step(app, photographer, clock):
    enrol_totp(photographer.client, photographer, clock)
    r = app.test_client().post("/api/auth/login", json={"login": photographer.login, "password": "wrong"})
    assert (r.status_code, r.json["error"]) == (401, "invalid_credentials")


def test_the_secret_and_the_recovery_codes_are_not_stored_in_clear(photographer, clock):
    secret, recovery = enrol_totp(photographer.client, photographer, clock)
    with session_scope() as db:
        stored = db.execute(
            text("SELECT totp_secret FROM users WHERE login = :l"), {"l": photographer.login}
        ).scalar_one()
        hashes = set(db.execute(text("SELECT code_hash FROM recovery_codes")).scalars())
    assert secret not in stored
    assert not hashes & {c.replace("-", "") for c in recovery} and len(hashes) == mfa.RECOVERY_COUNT


def test_confirming_needs_a_started_setup_and_the_right_code(photographer, clock):
    c = photographer.client
    assert c.post(f"{ME}/totp/confirm", json={"code": "123456"}).json["error"] == "mfa_not_started"
    c.post(f"{ME}/totp", json={"password": photographer.web_password})
    r = c.post(f"{ME}/totp/confirm", json={"code": "000000"})
    assert (r.status_code, r.json["error"], r.json["field"]) == (400, "invalid_mfa_code", "code")
    assert c.get(ME).json["totp"] is False  # a typo locks nobody out


def test_managing_factors_asks_for_the_password_again(photographer, clock):
    c = photographer.client
    for method, url in (("post", f"{ME}/totp"), ("post", f"{ME}/passkeys/options"), ("post", f"{ME}/email")):
        r = getattr(c, method)(url, json={"password": "wrong"})
        assert (r.status_code, r.json["error"], r.json["field"]) == (400, "wrong_password", "password"), url
    enrol_totp(c, photographer, clock)
    for method, url in (
        ("delete", f"{ME}/totp"),
        ("post", f"{ME}/recovery-codes"),
        ("delete", f"{ME}/email"),
    ):
        assert getattr(c, method)(url, json={"password": "wrong"}).status_code == 400, url
    assert c.post(f"{ME}/totp", json={"password": photographer.web_password}).json["error"] == "mfa_already"


def test_removing_the_last_factor_removes_the_recovery_codes(app, photographer, clock):
    c = photographer.client
    enrol_totp(c, photographer, clock)
    assert c.delete(f"{ME}/totp", json={"password": photographer.web_password}).status_code == 200
    s = c.get(ME).json
    assert (s["enabled"], s["recovery_remaining"]) == (False, 0)
    assert "mfa_required" not in sign_in(app, photographer)[1].json


def test_the_admin_can_have_a_second_factor_too(app, admin, clock):
    admin_user = types.SimpleNamespace(login="admin", web_password="admin-password-for-tests")
    secret, _ = enrol_totp(admin, admin_user, clock)
    client, r = sign_in(app, admin_user)
    assert r.json["mfa_required"] is True
    clock()
    assert answer(client, r.json["mfa_token"], method="totp", code=code_for(secret)).status_code == 200


# -- recovery codes -------------------------------------------------------------------------


def test_a_recovery_code_works_once(app, photographer, clock):
    _, recovery = enrol_totp(photographer.client, photographer, clock)
    token = sign_in(app, photographer)[1].json["mfa_token"]
    spaced = recovery[0].upper().replace("-", " ")  # typed from a printout
    assert answer(app.test_client(), token, method="recovery", code=spaced).status_code == 200
    token = sign_in(app, photographer)[1].json["mfa_token"]
    assert answer(app.test_client(), token, method="recovery", code=recovery[0]).status_code == 401
    assert photographer.client.get(ME).json["recovery_remaining"] == mfa.RECOVERY_COUNT - 1


def test_new_recovery_codes_replace_the_old_ones(app, photographer, clock):
    _, old = enrol_totp(photographer.client, photographer, clock)
    r = photographer.client.post(f"{ME}/recovery-codes", json={"password": photographer.web_password})
    assert r.status_code == 200 and not set(r.json["recovery_codes"]) & set(old)
    token = sign_in(app, photographer)[1].json["mfa_token"]
    assert answer(app.test_client(), token, method="recovery", code=old[0]).status_code == 401


def test_recovery_codes_need_a_factor(photographer):
    r = photographer.client.post(f"{ME}/recovery-codes", json={"password": photographer.web_password})
    assert (r.status_code, r.json["error"]) == (409, "recovery_needs_factor")


# -- passkeys and security keys -------------------------------------------------------------


def register_key(client, who, name="YubiKey") -> tuple[Authenticator, dict]:
    options = client.post(f"{ME}/passkeys/options", json={"password": who.web_password})
    assert options.status_code == 200, options.json
    key = Authenticator("photos.example.test", PUBLIC_URL)
    r = client.post(f"{ME}/passkeys", json={"name": name, "credential": key.register(options.json)})
    assert r.status_code == 201, r.json
    return key, r.json


def test_a_security_key_signs_in(app, photographer):
    key, first = register_key(photographer.client, photographer)
    assert len(first["recovery_codes"]) == mfa.RECOVERY_COUNT
    listed = photographer.client.get(ME).json["passkeys"]
    assert [p["name"] for p in listed] == ["YubiKey"] and listed[0]["last_used_at"] is None

    client, r = sign_in(app, photographer)
    assert r.json["methods"] == ["passkey", "recovery"]
    credential = key.assert_(r.json["passkey_options"])
    assert r.json["passkey_options"]["allowCredentials"][0]["transports"] == ["usb"]
    assert answer(client, r.json["mfa_token"], method="passkey", credential=credential).status_code == 200
    assert photographer.client.get(ME).json["passkeys"][0]["last_used_at"] is not None


def test_a_key_that_was_never_registered_is_refused(app, photographer):
    register_key(photographer.client, photographer)
    _, r = sign_in(app, photographer)
    stranger = Authenticator("photos.example.test", PUBLIC_URL)
    credential = stranger.assert_(r.json["passkey_options"])
    r = answer(app.test_client(), r.json["mfa_token"], method="passkey", credential=credential)
    assert (r.status_code, r.json["error"]) == (401, "invalid_mfa_code")


def test_an_answer_to_another_challenge_is_refused(app, photographer):
    key, _ = register_key(photographer.client, photographer)
    old = sign_in(app, photographer)[1].json
    new = sign_in(app, photographer)[1].json
    credential = key.assert_(old["passkey_options"])  # signed for the first sign-in
    assert (
        answer(app.test_client(), new["mfa_token"], method="passkey", credential=credential).status_code
        == 401
    )


def test_a_key_registered_for_another_site_is_refused(photographer):
    options = photographer.client.post(
        f"{ME}/passkeys/options", json={"password": photographer.web_password}
    ).json
    evil = Authenticator("photos.example.test", PUBLIC_URL)
    r = photographer.client.post(
        f"{ME}/passkeys", json={"credential": evil.register(options, origin="https://evil.test")}
    )
    assert (r.status_code, r.json["error"]) == (400, "invalid_passkey")
    assert photographer.client.get(ME).json["passkeys"] == []


def test_registering_needs_options_first_and_refuses_duplicates(photographer):
    key = Authenticator("photos.example.test", PUBLIC_URL)
    c = photographer.client
    options = c.post(f"{ME}/passkeys/options", json={"password": photographer.web_password}).json
    assert c.post(f"{ME}/passkeys", json={"credential": {"id": "x"}}).json["error"] == "invalid_passkey"
    assert c.post(f"{ME}/passkeys", json={"credential": key.register(options)}).status_code == 201
    assert (
        c.post(f"{ME}/passkeys", json={"credential": key.register(options)}).json["error"]
        == "mfa_not_started"
    )
    again = c.post(f"{ME}/passkeys/options", json={"password": photographer.web_password}).json
    assert [e["id"] for e in again["excludeCredentials"]] == [
        key.register(again)["id"]
    ]  # the browser skips it
    assert (
        c.post(f"{ME}/passkeys", json={"credential": key.register(again)}).json["error"] == "invalid_passkey"
    )


def test_removing_a_key(app, photographer):
    c = photographer.client
    register_key(c, photographer)
    key_id = c.get(ME).json["passkeys"][0]["id"]
    assert c.delete(f"{ME}/passkeys/{key_id}", json={"password": "wrong"}).status_code == 400
    assert (
        c.delete(f"{ME}/passkeys/{key_id}", json={"password": photographer.web_password}).status_code == 200
    )
    assert c.get(ME).json["enabled"] is False
    assert (
        c.delete(f"{ME}/passkeys/{key_id}", json={"password": photographer.web_password}).status_code == 404
    )


def test_a_key_of_another_account_cannot_be_removed(make_photographer):
    a, b = make_photographer(), make_photographer()
    register_key(a.client, a)
    key_id = a.client.get(ME).json["passkeys"][0]["id"]
    assert b.client.delete(f"{ME}/passkeys/{key_id}", json={"password": b.web_password}).status_code == 404
    assert a.client.get(ME).json["passkeys"]


def test_the_number_of_keys_is_limited(photographer, monkeypatch):
    monkeypatch.setattr(passkeys, "MAX_PASSKEYS", 2)
    for _ in range(2):
        register_key(photographer.client, photographer)
    r = photographer.client.post(f"{ME}/passkeys/options", json={"password": photographer.web_password})
    assert (r.status_code, r.json["error"]) == (409, "too_many_passkeys")


def test_passkeys_need_a_secure_address(admin, photographer):
    admin.put("/api/admin/settings", json={"public_url": "http://photos.example.test"})
    assert photographer.client.get(ME).json["passkeys_available"] is False
    r = photographer.client.post(f"{ME}/passkeys/options", json={"password": photographer.web_password})
    assert (r.status_code, r.json["error"]) == (409, "passkeys_unavailable")


# -- e-mailed codes -------------------------------------------------------------------------


def last_code(outbox: Outbox) -> str:
    return re.search(r"\b(\d{6})\b", outbox.sent[-1]["body"]).group(1)


def enable_email(client, who, outbox):
    assert client.post(f"{ME}/email", json={"password": who.web_password}).status_code == 200
    return client.post(f"{ME}/email/confirm", json={"code": last_code(outbox)})


def test_the_code_must_arrive_before_e_mail_becomes_a_factor(photographer, outbox):
    c = photographer.client
    assert c.get(ME).json["email"]["available"] is True
    assert c.post(f"{ME}/email", json={"password": photographer.web_password}).status_code == 200
    assert outbox.sent[-1]["to"] == photographer.email and "erclair" in outbox.sent[-1]["subject"]
    r = c.post(f"{ME}/email/confirm", json={"code": "000000"})
    assert (r.status_code, r.json["error"]) == (400, "invalid_mfa_code")
    assert c.get(ME).json["email"]["enabled"] is False
    r = c.post(f"{ME}/email/confirm", json={"code": last_code(outbox)})
    assert r.status_code == 200 and len(r.json["recovery_codes"]) == mfa.RECOVERY_COUNT
    assert c.get(ME).json["email"]["enabled"] is True


def test_e_mail_needs_mail_and_an_address(photographer, make_photographer, outbox, admin, monkeypatch):
    nobody = make_photographer(email=None)
    r = nobody.client.post(f"{ME}/email", json={"password": nobody.web_password})
    assert (r.status_code, r.json["error"]) == (400, "mfa_needs_email")
    admin.put("/api/admin/settings", json={"mail_provider": "none"})
    r = photographer.client.post(f"{ME}/email", json={"password": photographer.web_password})
    assert (r.status_code, r.json["error"]) == (409, "mail_not_configured")


def test_signing_in_with_a_code_sent_by_e_mail(app, photographer, outbox):
    enable_email(photographer.client, photographer, outbox)
    client, r = sign_in(app, photographer)
    assert r.json["methods"] == ["email", "recovery"] and r.json["email_hint"].endswith("@erclair.test")
    assert photographer.email not in str(r.json)  # only the masked address leaves
    token, before = r.json["mfa_token"], len(outbox.sent)
    assert client.post("/api/auth/mfa/email", json={"mfa_token": token}).status_code == 200
    assert len(outbox.sent) == before + 1 and outbox.sent[-1]["to"] == photographer.email
    code = last_code(outbox)
    assert answer(client, token, method="email", code="000000").status_code == 401
    assert answer(client, token, method="email", code=code).status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_an_e_mailed_code_works_once_and_only_for_its_sign_in(app, photographer, outbox):
    enable_email(photographer.client, photographer, outbox)
    a = sign_in(app, photographer)[1].json["mfa_token"]
    b = sign_in(app, photographer)[1].json["mfa_token"]
    for token in (a, b):
        app.test_client().post("/api/auth/mfa/email", json={"mfa_token": token})
    code_b = last_code(outbox)
    assert (
        answer(app.test_client(), a, method="email", code=code_b).status_code == 401
    )  # another sign-in's code
    assert answer(app.test_client(), b, method="email", code=code_b).status_code == 200
    assert answer(app.test_client(), b, method="email", code=code_b).status_code == 401  # spent


def test_an_e_mailed_code_expires(app, photographer, outbox):
    enable_email(photographer.client, photographer, outbox)
    token = sign_in(app, photographer)[1].json["mfa_token"]
    app.test_client().post("/api/auth/mfa/email", json={"mfa_token": token})
    with session_scope() as db:
        db.execute(text("UPDATE mfa_challenges SET email_sent_at = now() - interval '11 minutes'"))
    assert answer(app.test_client(), token, method="email", code=last_code(outbox)).status_code == 401


def test_codes_are_not_sent_too_often(app, photographer, outbox, monkeypatch):
    enable_email(photographer.client, photographer, outbox)
    token = sign_in(app, photographer)[1].json["mfa_token"]
    send = lambda: app.test_client().post("/api/auth/mfa/email", json={"mfa_token": token})  # noqa: E731
    assert send().status_code == 200
    r = send()
    assert (r.status_code, r.json["error"]) == (429, "mfa_email_too_soon")
    monkeypatch.setattr(email_code, "EMAIL_COOLDOWN", timedelta(0))
    for _ in range(mfa.EMAIL_MAX_SENDS - 1):
        assert send().status_code == 200
    assert send().status_code == 429


def test_codes_are_limited_per_account_however_many_sign_ins(app, photographer, outbox):
    enable_email(photographer.client, photographer, outbox)
    answers = []
    for _ in range(10):  # the code that set it up was the first of the day
        token = sign_in(app, photographer)[1].json["mfa_token"]
        answers.append(app.test_client().post("/api/auth/mfa/email", json={"mfa_token": token}))
    assert [r.status_code for r in answers] == [200] * 9 + [429]
    assert answers[-1].json["error"] == "mail_limit_reached"
    assert len(outbox.sent) == 10


def test_the_e_mail_method_is_not_offered_to_whoever_did_not_set_it_up(app, photographer, outbox, clock):
    enrol_totp(photographer.client, photographer, clock)
    token = sign_in(app, photographer)[1].json["mfa_token"]
    r = app.test_client().post("/api/auth/mfa/email", json={"mfa_token": token})
    assert (r.status_code, r.json["error"]) == (400, "mfa_not_enabled")


def test_changing_the_address_turns_the_e_mail_factor_off(photographer, outbox):
    c = photographer.client
    enable_email(c, photographer, outbox)
    change_address(photographer, outbox, "new@erclair.test")
    s = c.get(ME).json
    assert (s["email"]["enabled"], s["enabled"], s["recovery_remaining"]) == (False, False, 0)


# -- requiring a second factor --------------------------------------------------------------


def test_nothing_is_required_by_default(photographer):
    assert photographer.client.get("/api/me/space").status_code == 200
    assert photographer.client.get("/api/auth/me").json["mfa_setup_required"] is False


def test_the_requirement_sends_accounts_without_a_factor_to_set_one_up(app, admin, photographer, clock):
    r = admin.put("/api/admin/settings", json={"require_2fa": "true"})
    assert r.status_code == 200
    client, r = sign_in(app, photographer)
    assert r.status_code == 200 and r.json["mfa_setup_required"] is True  # it signs in, to set one up
    blocked = client.get("/api/me/space")
    assert (blocked.status_code, blocked.json["error"]) == (403, "mfa_setup_required")
    assert client.get("/api/me/imports").status_code == 403
    assert client.get("/api/auth/me").json["mfa_setup_required"] is True
    assert client.get(ME).json["setup_required"] is True
    assert client.post("/api/auth/logout").status_code == 200

    client, _ = sign_in(app, photographer)
    enrol_totp(client, photographer, clock)
    assert client.get("/api/me/space").status_code == 200
    assert client.get("/api/auth/me").json["mfa_setup_required"] is False


def test_the_requirement_applies_to_the_admin_too(app, admin):
    admin.put("/api/admin/settings", json={"require_2fa": "true"})
    assert admin.get("/api/admin/users").status_code == 403
    assert admin.put("/api/admin/settings", json={"require_2fa": "false"}).status_code == 403  # set up first
    assert admin.get(ME).status_code == 200


def test_removing_the_last_factor_under_the_requirement_blocks_again(admin, photographer, clock):
    enrol_totp(photographer.client, photographer, clock)
    admin.put("/api/admin/settings", json={"require_2fa": "true"})
    assert photographer.client.get("/api/me/space").status_code == 200
    photographer.client.delete(f"{ME}/totp", json={"password": photographer.web_password})
    assert photographer.client.get("/api/me/space").status_code == 403


def test_the_environment_variable_decides_and_locks_the_setting(admin, photographer, monkeypatch, clock):
    admin_user = types.SimpleNamespace(login="admin", web_password="admin-password-for-tests")
    enrol_totp(admin, admin_user, clock)  # the requirement applies to the admin as well
    monkeypatch.setenv("API_REQUIRE_2FA", "true")
    assert photographer.client.get("/api/me/space").status_code == 403
    listed = {s["key"]: s for s in admin.get("/api/admin/settings").json["settings"]}["require_2fa"]
    assert (listed["value"], listed["locked"]) == ("true", True)
    r = admin.put("/api/admin/settings", json={"require_2fa": "false"})
    assert (r.status_code, r.json["error"]) == (409, "setting_locked")


def test_an_invalid_value_is_refused(admin):
    r = admin.put("/api/admin/settings", json={"require_2fa": "sometimes"})
    assert (r.status_code, r.json["field"]) == (400, "require_2fa")


# -- the admin, when someone loses everything -----------------------------------------------


def test_the_admin_can_remove_every_factor_of_an_account(app, admin, photographer, clock):
    enrol_totp(photographer.client, photographer, clock)
    other = sign_in(app, photographer)  # holds a token, not a session
    r = admin.delete(f"/api/admin/users/{photographer.id}/mfa")
    assert r.status_code == 200
    assert photographer.client.get("/api/auth/me").status_code == 401  # signed out everywhere
    client, r = sign_in(app, photographer)
    assert r.status_code == 200 and "mfa_required" not in r.json
    assert (
        answer(app.test_client(), other[1].json["mfa_token"], method="totp", code="000000").json["error"]
        == "mfa_expired"
    )
    s = client.get(ME).json
    assert (s["enabled"], s["recovery_remaining"]) == (False, 0)


def test_only_the_admin_can_do_that(photographer, make_photographer):
    other = make_photographer()
    assert photographer.client.delete(f"/api/admin/users/{other.id}/mfa").status_code == 403


def test_a_suspended_account_cannot_finish_signing_in(app, admin, photographer, clock):
    secret, _ = enrol_totp(photographer.client, photographer, clock)
    token = sign_in(app, photographer)[1].json["mfa_token"]
    admin.patch(f"/api/admin/users/{photographer.id}", json={"disabled": True})
    clock()
    assert answer(app.test_client(), token, method="totp", code=code_for(secret)).status_code == 401


def test_the_unknown_method_is_refused(app, photographer, clock):
    enrol_totp(photographer.client, photographer, clock)
    token = sign_in(app, photographer)[1].json["mfa_token"]
    assert answer(app.test_client(), token, method="sms", code="1").json["error"] == "invalid_input"


def test_attempts_are_counted(app, photographer, clock):
    secret, _ = enrol_totp(photographer.client, photographer, clock)
    labels = [("totp", "invalid"), ("totp", "success")]
    before = [sample("erclair_api_mfa_attempts_total", method=m, result=r) for m, r in labels]
    token = sign_in(app, photographer)[1].json["mfa_token"]
    answer(app.test_client(), token, method="totp", code="000000")
    clock()
    answer(app.test_client(), token, method="totp", code=code_for(secret))
    after = [sample("erclair_api_mfa_attempts_total", method=m, result=r) for m, r in labels]
    assert after == [b + 1 for b in before]
