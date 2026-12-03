"""The SFTPGo client of the ingest area: tokens, claim names and quarantine."""

from datetime import UTC, datetime

import pytest
from prometheus_client import REGISTRY
from support import FakeSFTPGo, Reply, ingest_area

from erclair_worker.ingest_area import NAME_LIMIT, IngestError, IngestFile, claim_name, parse_claim_name

AT = datetime(2026, 5, 1, 12, 0, 30, tzinfo=UTC)


def sent(path: str) -> IngestFile:
    return IngestFile("ana", path, f"/ingest/ana{path}", 3, AT)


@pytest.mark.parametrize(
    "path", ["/DSC1.JPG", "/DCIM/100MSDCF/DSC1.JPG", "/a b/%2F ~/é+&.JPG", "/12~34/x~y.JPG"]
)
def test_a_claim_name_keeps_the_upload_time_and_the_path(path):
    name = claim_name(sent(path))
    assert "/" not in name and parse_claim_name(name) == (AT, path)


@pytest.mark.parametrize("filename", ["DSC1.JPG", "é" * 200 + ".JPG"])
def test_a_claim_name_always_fits_a_file_system(filename):
    name = claim_name(sent("/" + "folder/" * 60 + filename))
    assert len(name.encode()) <= NAME_LIMIT
    parsed = parse_claim_name(name)
    assert parsed is not None and parsed[1].endswith(".JPG") and parsed[0] == AT


@pytest.mark.parametrize("name", ["DSC1.JPG", "~DSC1.JPG", "123~", "12a~DSC1.JPG"])
def test_other_names_are_not_claims(name):
    assert parse_claim_name(name) is None


def test_the_claim_name_the_api_reads():
    """api/tests/unit/test_ingest_area.py reads the same vector."""
    at = datetime.fromtimestamp(1700000000, UTC)
    file = IngestFile("ana", "/DCIM/100%/DSC1.JPG", "/ingest/ana/DCIM/100%/DSC1.JPG", 3, at)
    assert claim_name(file) == "1700000000~DCIM%2F100%25%2FDSC1.JPG"


def test_uploads_walk_every_folder_of_every_account():
    server = FakeSFTPGo()
    server.upload("ingest/ana/DCIM/100MSDCF/DSC1.JPG", b"abc", AT)
    server.upload("ingest/ben/empty.JPG", b"", AT)  # SFTPGo omits the size of an empty file
    server.upload("ingest/stray.txt", b"x", AT)  # outside any account: not a camera's
    found = {(f.ftp_username, f.ftp_path, f.filename, f.size) for f in ingest_area(server).uploads()}
    assert found == {("ana", "/DCIM/100MSDCF/DSC1.JPG", "DSC1.JPG", 3), ("ben", "/empty.JPG", "empty.JPG", 0)}


def test_an_empty_server_has_nothing_to_take():
    area = ingest_area(FakeSFTPGo())  # neither ingest/ nor processing/ exists yet
    assert list(area.uploads()) == [] and area.claimed() == []


def test_the_token_is_reused_then_renewed_when_refused_or_old():
    server = FakeSFTPGo()
    area = ingest_area(server)
    area.claimed()
    area.claimed()
    assert server.tokens == 1
    server.rejected_tokens.add("token-1")  # SFTPGo restarted
    area.claimed()
    assert server.tokens == 2
    area._token_at -= 3600
    area.claimed()
    assert server.tokens == 3


def test_refusals_raise():
    server = FakeSFTPGo()
    area = ingest_area(server)
    server.rejected_tokens |= {"token-1", "token-2"}  # renewing did not help
    with pytest.raises(IngestError) as error:
        area.claimed()
    assert error.value.status == 401
    area = ingest_area(server)
    area.auth = ("erclair-service", "wrong")
    with pytest.raises(IngestError, match="cannot sign in"):
        area.claimed()


def test_quarantine_keeps_the_camera_path_and_fails_loudly():
    server = FakeSFTPGo()
    server.upload("processing/ana/1~DCIM%2Fx.JPG", b"abc", AT)
    area = ingest_area(server)
    (file,) = area.claimed()
    area.quarantine(file, "invalid")
    assert server.files == {"quarantine/invalid/ana/DCIM/x.JPG": b"abc"}
    with pytest.raises(IngestError, match="could not be moved"):
        area.quarantine(file, "invalid")
    area.delete(file)  # already gone: fine


@pytest.mark.parametrize("area_name", ["ingest", "processing"])
def test_an_account_that_cannot_be_listed_does_not_hide_the_others(area_name, monkeypatch, caplog):
    server = FakeSFTPGo()
    name = "DSC1.JPG" if area_name == "ingest" else "1~DSC1.JPG"
    for username in ("ana", "ben"):
        server.upload(f"{area_name}/{username}/{name}", b"abc", AT)
    real = server.request

    def broken_for_ana(method, url, **kw):
        return Reply(500) if kw["params"]["path"] == f"/{area_name}/ana" else real(method, url, **kw)

    monkeypatch.setattr(server, "request", broken_for_ana)
    area = ingest_area(server)
    errors = REGISTRY.get_sample_value("erclair_worker_errors_total", {"kind": "list"}) or 0
    files = area.uploads() if area_name == "ingest" else area.claimed()
    assert [f.ftp_username for f in files] == ["ben"]
    assert f"could not list /{area_name}/ana" in caplog.text
    assert REGISTRY.get_sample_value("erclair_worker_errors_total", {"kind": "list"}) == errors + 1


def test_a_server_error_raises(monkeypatch):
    server = FakeSFTPGo()
    area = ingest_area(server)
    monkeypatch.setattr(server, "request", lambda *a, **k: Reply(503, {"message": "starting"}))
    with pytest.raises(IngestError, match="503"):
        list(area.uploads())
