"""The API's view of the ingest area, against a scripted HTTP transport (no server)."""

import json

import pytest
import requests
from fakes import FakeSFTPGo, make_config

from erclair_api.integrations.ingest_area import HEALTH_TTL, IngestArea, parse_claim_name
from erclair_api.integrations.sftpgo import SFTPGoError

DIR = 1 << 31


class Reply:
    def __init__(self, status: int, body=None):
        self.status_code = status
        self.text = "" if body is None else json.dumps(body)

    def json(self):
        return json.loads(self.text)


class Transport:
    """Answers the user API: `listings` by folder (404 otherwise); `sign_ins` are the token statuses, in turn."""

    def __init__(self, listings=None, sign_ins=(200,), refuse: int | None = None):
        self.listings = listings or {}
        self.sign_ins = list(sign_ins)
        self.refuse = refuse
        self.calls: list[tuple[str, str]] = []
        self.auth = None

    def get(self, url, auth, timeout):
        self.auth = auth
        status = self.sign_ins.pop(0) if len(self.sign_ins) > 1 else self.sign_ins[0]
        return Reply(status, {"access_token": "tok"})

    def request(self, method, url, headers, params, timeout):
        assert headers == {"Authorization": "Bearer tok"}
        self.calls.append((method, params["path"]))
        if self.refuse:
            return Reply(self.refuse)
        if method == "GET" and params["path"] in self.listings:
            return Reply(200, self.listings[params["path"]])
        return Reply(404)


def area(transport: Transport) -> tuple[IngestArea, FakeSFTPGo]:
    server = FakeSFTPGo()
    ingest = IngestArea(make_config(), server)  # ty: ignore[invalid-argument-type] -- a fake
    ingest._http = transport
    return ingest, server


def entry(name: str, size: int = 0, minute: int = 0) -> dict:
    return {"name": name, "mode": 0o644, "size": size, "last_modified": f"2026-11-17T10:0{minute}:00Z"}


def folder(name: str) -> dict:
    return {"name": name, "mode": DIR | 0o755, "last_modified": "2026-11-17T10:00:00Z"}


# The worker writes these names (worker/tests/test_ingest_area.py checks the same vector).
CLAIM = "1700000000~DCIM%2F100%25%2FDSC1.JPG"


def test_claim_names_are_read_as_the_worker_writes_them():
    parsed = parse_claim_name(CLAIM)
    assert parsed is not None
    assert (parsed[0].isoformat(), parsed[1]) == ("2023-11-14T22:13:20+00:00", "DCIM/100%/DSC1.JPG")
    assert parse_claim_name("notes.txt") is None


def test_pending_files_are_those_uploaded_and_those_claimed_newest_first():
    transport = Transport(
        {
            "/ingest/lea": [
                folder("DCIM"),
                {"name": "empty.JPG", "mode": 0o644, "last_modified": "2026-11-17T10:00:00Z"},
            ],
            "/ingest/lea/DCIM": [entry("DSC2.ARW", 200, minute=5)],
            "/processing/lea": [entry(CLAIM, 100), entry("stray", 1)],
        }
    )
    ingest, _ = area(transport)
    assert ingest.pending("lea") == [
        {"path": "DCIM/DSC2.ARW", "size_bytes": 200, "uploaded_at": "2026-11-17T10:05:00+00:00"},
        {"path": "empty.JPG", "size_bytes": 0, "uploaded_at": "2026-11-17T10:00:00+00:00"},
        {"path": "DCIM/100%/DSC1.JPG", "size_bytes": 100, "uploaded_at": "2023-11-14T22:13:20+00:00"},
    ]
    assert [p["path"] for p in ingest.pending("lea", limit=1)] == ["DCIM/DSC2.ARW"]
    assert transport.auth == ("erclair-service", "service-pass")


def test_a_file_still_being_sent_is_not_pending():
    partial = entry(".sftpgo-upload.dcpodl5m4hpc73b6ec20.DSC1.JPG", 100)
    listings = {
        "/ingest/lea": [folder("DCIM"), partial],
        "/ingest/lea/DCIM": [partial, entry("DSC2.JPG", 200)],
    }
    ingest, _ = area(Transport(listings))
    assert [p["path"] for p in ingest.pending("lea")] == ["DCIM/DSC2.JPG"]


def test_nothing_pending_for_a_camera_that_never_sent_anything():
    ingest, _ = area(Transport())
    assert ingest.pending("ghost") == []


def test_delete_removes_both_folders_missing_or_not():
    transport = Transport()
    ingest, _ = area(transport)
    ingest.delete("lea")
    assert transport.calls == [("DELETE", "/ingest/lea"), ("DELETE", "/processing/lea")]


def test_a_missing_service_account_is_created_on_first_use():
    ingest, server = area(Transport(sign_ins=(401, 200)))
    assert ingest.pending("lea") == []
    assert server.service_ensured == 1


@pytest.mark.parametrize(
    ("transport", "state"),
    [
        (Transport({"/": []}), "ok"),
        (Transport(sign_ins=(401,)), "access_denied"),
        (Transport(refuse=403), "access_denied"),
        (Transport(refuse=401), "access_denied"),
        (Transport(refuse=500), "unreachable"),
    ],
)
def test_check_names_what_is_wrong(transport, state):
    ingest, _ = area(transport)
    assert ingest.check() == state


def test_check_survives_a_server_that_does_not_answer():
    transport = Transport()

    def down(*_args, **_kw):
        raise requests.ConnectionError("down")

    transport.request = down
    ingest, _ = area(transport)
    assert ingest.check() == "unreachable"
    with pytest.raises(requests.ConnectionError):
        ingest.pending("lea")


def test_refusals_raise():
    ingest, _ = area(Transport(refuse=500))
    with pytest.raises(SFTPGoError):
        ingest.delete("lea")


def test_health_reuses_a_check_for_a_while(monkeypatch):
    ingest, _ = area(Transport())
    clock = [1000.0]
    checks = []
    monkeypatch.setattr("erclair_api.integrations.ingest_area.time.monotonic", lambda: clock[0])
    monkeypatch.setattr(ingest, "check", lambda: checks.append(1) or "ok")
    ingest.health()
    clock[0] += HEALTH_TTL - 1
    assert ingest.health() == "ok" and len(checks) == 1
    clock[0] += 1
    ingest.health()
    assert len(checks) == 2
