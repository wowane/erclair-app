"""Audit trail: what is recorded, what is never recorded, who can read it, retention, export."""

import csv
import io
import json
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from erclair_api.db import session_scope
from erclair_api.db.models import AuditEvent
from erclair_api.observability import audit

from .conftest import ADMIN_LOGIN
from .test_mfa import answer, clock, enrol_totp, sign_in  # noqa: F401  (clock is a fixture)

ME = "/api/me/mfa"


def events(*actions: str) -> list[AuditEvent]:
    with session_scope() as db:
        query = select(AuditEvent).order_by(AuditEvent.id)
        if actions:
            query = query.where(AuditEvent.action.in_(actions))
        return list(db.scalars(query))


def only(action: str) -> AuditEvent:
    found = events(action)
    assert len(found) == 1, [e.action for e in events()]
    return found[0]


def test_admin_resets_are_recorded_with_actor_and_target(admin, photographer):
    admin.delete(f"/api/admin/users/{photographer.id}/mfa")
    admin.post(f"/api/admin/users/{photographer.id}/web-password")
    admin.post(f"/api/admin/users/{photographer.id}/ftp-password")
    for action in ("mfa.reset", "user.web_password_reset", "user.ftp_password_rotated"):
        e = only(action)
        assert (e.actor_login, e.target_login, e.target_id, e.outcome) == (
            ADMIN_LOGIN,
            photographer.login,
            photographer.id,
            "success",
        )
        assert e.actor_id and e.user_agent


def test_no_secret_ever_reaches_the_trail(admin, photographer):
    r = admin.post(f"/api/admin/users/{photographer.id}/web-password")
    ftp = admin.post(f"/api/admin/users/{photographer.id}/ftp-password")
    admin.put("/api/admin/settings", json={"smtp_password": "hunter2-super-secret"})
    dump = json.dumps([audit.serialize(e) for e in events()])
    for secret in (
        r.json["web_password"],
        ftp.json["ftp_password"],
        "hunter2-super-secret",
        photographer.web_password,
    ):
        assert secret not in dump
    assert only("settings.updated").detail == {"keys": ["smtp_password"]}


def test_failed_sign_in_is_recorded_without_the_password(app, photographer):
    c = app.test_client()
    c.post("/api/auth/login", json={"login": photographer.login, "password": "wrong-password-xyz"})
    c.post("/api/auth/login", json={"login": "nobody", "password": "wrong-password-xyz"})
    known, unknown = events("auth.login_failed")
    assert (known.outcome, known.actor_login, known.actor_id) == (
        "failure",
        photographer.login,
        photographer.id,
    )
    assert (unknown.actor_login, unknown.actor_id) == ("nobody", None)
    assert "wrong-password-xyz" not in json.dumps([audit.serialize(known), audit.serialize(unknown)])


def test_sign_in_logout_and_password_change(app, photographer):
    assert events("auth.login")[-1].detail == {"method": "password"}
    photographer.client.post(
        "/api/auth/password",
        json={"current_password": "nope-nope-nope", "new_password": "Another-long-pass-1"},
    )
    r = photographer.client.post(
        "/api/auth/password",
        json={"current_password": photographer.web_password, "new_password": "Another-long-pass-1"},
    )
    assert r.status_code == 200
    failed, done = events("auth.password_changed")
    assert (failed.outcome, done.outcome) == ("failure", "success")
    photographer.client.post("/api/auth/logout", json={})
    assert only("auth.logout").actor_login == photographer.login


def test_second_factor_lifecycle_and_failed_codes(app, photographer, clock):  # noqa: F811
    enrol_totp(photographer.client, photographer, clock)
    assert only("mfa.totp_enabled").actor_id == photographer.id
    _, r = sign_in(app, photographer)
    token = r.json["mfa_token"]
    answer(app.test_client(), token, method="totp", code="000000")
    failed = only("auth.mfa_failed")
    assert failed.outcome == "failure" and failed.detail == {"method": "totp", "failures": 1}
    assert failed.actor_login == photographer.login


def test_non_admin_hitting_an_admin_route_is_recorded(photographer):
    photographer.client.get("/api/admin/users")
    e = only("access.denied")
    assert (e.outcome, e.actor_id, e.detail["path"]) == ("denied", photographer.id, "/api/admin/users")


def test_deleted_account_stays_in_the_trail(admin, make_photographer):
    p = make_photographer()
    admin.delete(f"/api/admin/users/{p.id}")
    e = only("user.deleted")
    assert (e.target_login, e.target_id) == (p.login, p.id)  # no foreign key: the trail outlives the account


def test_photographer_cannot_read_or_export_the_trail(app, photographer):
    for path in ("/api/admin/audit", "/api/admin/audit/export"):
        assert photographer.client.get(path).status_code == 403
        assert app.test_client().get(path).status_code == 401


def test_listing_filters_and_pages(admin, photographer):
    admin.delete(f"/api/admin/users/{photographer.id}/mfa")
    r = admin.get("/api/admin/audit?action=mfa.reset")
    assert [e["action"] for e in r.json["events"]] == ["mfa.reset"] and "mfa.reset" in r.json["actions"]
    r = admin.get(f"/api/admin/audit?user={photographer.login}")
    assert r.json["events"] and all(
        photographer.login in (e["actor_login"], e["target_login"]) for e in r.json["events"]
    )
    first = admin.get("/api/admin/audit?limit=2").json
    assert len(first["events"]) == 2 and first["next_cursor"]
    second = admin.get(f"/api/admin/audit?limit=2&cursor={first['next_cursor']}").json
    assert {e["id"] for e in first["events"]}.isdisjoint(e["id"] for e in second["events"])
    assert admin.get("/api/admin/audit?action=nope").json["error"] == "invalid_input"
    assert admin.get("/api/admin/audit?since=yesterday").json["field"] == "since"
    assert admin.get("/api/admin/audit?until=2999-01-01").status_code == 200
    assert admin.get("/api/admin/audit?since=2999-01-01").json["events"] == []
    assert admin.get("/api/admin/audit?cursor=garbage").json["error"] == "invalid_cursor"


def test_export_csv_and_jsonl_are_recorded(admin, photographer):
    admin.delete(f"/api/admin/users/{photographer.id}/mfa")
    r = admin.get("/api/admin/audit/export?format=csv&action=mfa.reset")
    assert r.status_code == 200 and r.mimetype == "text/csv"
    assert (
        "attachment" in r.headers["Content-Disposition"] and r.headers["Cache-Control"] == "private, no-store"
    )
    rows = list(csv.DictReader(io.StringIO(r.get_data(as_text=True))))
    assert [row["action"] for row in rows] == ["mfa.reset"] and rows[0]["target_login"] == photographer.login
    r = admin.get("/api/admin/audit/export?format=jsonl")
    lines = [json.loads(line) for line in r.get_data(as_text=True).splitlines()]
    assert lines and lines == sorted(lines, key=lambda e: e["id"])
    assert [e.detail["format"] for e in events("audit.exported")] == ["csv", "jsonl"]
    assert admin.get("/api/admin/audit/export?format=xml").json["field"] == "format"


def test_retention_purges_old_events_only(admin, photographer):
    old = only_first = events()[0]
    with session_scope() as db:
        db.execute(
            update(AuditEvent)
            .where(AuditEvent.id == only_first.id)
            .values(at=datetime.now(UTC) - timedelta(days=400))
        )
    assert audit.purge(0) == 0  # 0 keeps everything
    assert audit.purge(365) == 1
    assert old.id not in {e.id for e in events()} and events()


def test_every_event_is_also_printed_on_stdout_whatever_the_log_level(admin, photographer, caplog):
    audit.trail.addHandler(caplog.handler)  # the trail does not propagate: listen to it directly
    try:
        logging.getLogger().setLevel(logging.CRITICAL)
        admin.delete(f"/api/admin/users/{photographer.id}/mfa")
    finally:
        audit.trail.removeHandler(caplog.handler)
        logging.getLogger().setLevel(logging.WARNING)
    printed = [json.loads(r.getMessage()) for r in caplog.records if r.name == "erclair.audit"]
    assert [p["action"] for p in printed] == ["mfa.reset"] and printed[0]["audit"] is True
    assert printed[0]["target_login"] == photographer.login and "password" not in json.dumps(printed[0])


def test_a_broken_trail_never_blocks_the_action(admin, photographer, monkeypatch):
    monkeypatch.setattr(audit, "AuditEvent", None)
    assert admin.delete(f"/api/admin/users/{photographer.id}/mfa").status_code == 200
