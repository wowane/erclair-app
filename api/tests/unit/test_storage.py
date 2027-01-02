"""S3 access with botocore's Stubber: exact requests, no network."""

from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

import pytest
from botocore.stub import Stubber
from fakes import make_config

from erclair_api.integrations.storage import HEALTH_TTL, Storage, attachment
from erclair_api.library import expiry

LIBRARY = "erclair-library"


@pytest.fixture
def storage():
    s = Storage(make_config())
    with Stubber(s.s3) as stub:
        s.stub = stub
        yield s
        stub.assert_no_pending_responses()


def obj(key: str, size: int = 10, minute: int = 0) -> dict:
    return {"Key": key, "Size": size, "LastModified": datetime(2026, 11, 17, 10, minute, tzinfo=UTC)}


def test_delete_library_deletes_every_page(storage):
    page1 = [obj(f"library/u/{i}.jpg") for i in range(2)]
    storage.stub.add_response(
        "list_objects_v2",
        {"Contents": page1, "IsTruncated": True, "NextContinuationToken": "next"},
        {"Bucket": LIBRARY, "Prefix": "library/u/"},
    )
    storage.stub.add_response(
        "delete_objects",
        {},
        {"Bucket": LIBRARY, "Delete": {"Objects": [{"Key": o["Key"]} for o in page1], "Quiet": True}},
    )
    storage.stub.add_response(
        "list_objects_v2",
        {"Contents": [obj("library/u/2.jpg")]},
        {"Bucket": LIBRARY, "Prefix": "library/u/", "ContinuationToken": "next"},
    )
    storage.stub.add_response(
        "delete_objects",
        {},
        {"Bucket": LIBRARY, "Delete": {"Objects": [{"Key": "library/u/2.jpg"}], "Quiet": True}},
    )
    assert storage.delete_library("u") == 3


def test_delete_library_on_nothing(storage):
    storage.stub.add_response("list_objects_v2", {}, {"Bucket": LIBRARY, "Prefix": "library/ghost/"})
    assert storage.delete_library("ghost") == 0


def test_delete_keys_batches_by_a_thousand(storage):
    keys = [f"library/u/{i}.jpg" for i in range(1001)]
    for batch in (keys[:1000], keys[1000:]):
        storage.stub.add_response(
            "delete_objects",
            {},
            {"Bucket": LIBRARY, "Delete": {"Objects": [{"Key": k} for k in batch], "Quiet": True}},
        )
    storage.delete_keys(keys)
    storage.delete_keys([])  # no request at all


@pytest.fixture
def bounded():
    s = Storage(make_config())
    with Stubber(s.bounded) as stub:
        s.stub = stub
        yield s
        stub.assert_no_pending_responses()


def deleting(keys: list[str]) -> dict:
    return {"Bucket": LIBRARY, "Delete": {"Objects": [{"Key": k} for k in keys], "Quiet": True}}


def test_try_delete_tells_what_s3_refuses(bounded, caplog):
    """S3 answers 200 and lists the objects it kept; one already gone is not a refusal."""
    keys = ["library/u/a.jpg", "library/u/b.jpg", "library/u/c.jpg"]
    errors = [{"Key": keys[0], "Code": "AccessDenied"}, {"Key": keys[1], "Code": "NoSuchKey"}]
    bounded.stub.add_response("delete_objects", {"Errors": errors}, deleting(keys))
    assert bounded.try_delete(keys) == {keys[0]}
    assert "refused to delete 1 objects (AccessDenied)" in caplog.text
    assert bounded.try_delete([]) == set()  # no request at all


@pytest.mark.parametrize("error", [{"Code": "InternalError"}, {"Key": "a.jpg", "Code": "InternalError"}])
def test_try_delete_trusts_nothing_when_it_cannot_tell_which(bounded, error):
    keys = ["library/u/a.jpg", "library/u/b.jpg"]
    bounded.stub.add_response("delete_objects", {"Errors": [error]}, deleting(keys))
    assert bounded.try_delete(keys) == set(keys)


def test_list_archives_goes_by_folder(bounded):
    prefix = "library/u/archives/a/"
    bounded.stub.add_response(
        "list_objects_v2", {"Contents": [obj(f"{prefix}f.zip")]}, {"Bucket": LIBRARY, "Prefix": prefix}
    )
    assert bounded.list_archives("u", "a") == [f"{prefix}f.zip"]


def test_what_expires_never_waits_long_for_s3(bounded):
    """Two requests at most are under way when the time of a call is up (library/expiry.py)."""
    config = bounded.bounded.meta.config
    assert config.retries["total_max_attempts"] == 1
    assert (
        expiry.BUDGET + 2 * (config.connect_timeout + config.read_timeout) < 30
    )  # gunicorn's default timeout


@pytest.fixture
def probe():
    s = Storage(make_config())
    with Stubber(s.probe) as stub:
        s.stub = stub
        yield s
        stub.assert_no_pending_responses()


def listing(bucket: str) -> dict:
    return {"Bucket": bucket, "MaxKeys": 1}


def test_check_lists_the_library_and_nothing_else(probe):
    probe.stub.add_response("list_objects_v2", {}, listing(LIBRARY))
    assert probe.check() == "ok"


@pytest.mark.parametrize(
    ("code", "status", "state"),
    [
        ("NoSuchBucket", 404, "missing"),
        ("AccessDenied", 403, "access_denied"),
        ("InvalidAccessKeyId", 403, "access_denied"),
        ("InternalError", 500, "unreachable"),
    ],
)
def test_check_names_what_is_wrong_with_the_bucket(probe, code, status, state):
    probe.stub.add_client_error("list_objects_v2", code, http_status_code=status)
    assert probe.check() == state


def test_check_gives_up_quickly_on_a_server_that_does_not_answer():
    storage = Storage(make_config(s3_endpoint="http://127.0.0.1:1"))
    assert storage.check() == "unreachable"


def test_health_reuses_a_check_for_a_while(monkeypatch):
    storage = Storage(make_config())
    clock = [1000.0]
    checks = []
    monkeypatch.setattr("erclair_api.integrations.storage.time.monotonic", lambda: clock[0])
    monkeypatch.setattr(storage, "check", lambda: checks.append(1) or "ok")
    storage.health()
    clock[0] += HEALTH_TTL - 1
    storage.health()
    assert len(checks) == 1
    clock[0] += 1
    storage.health()
    assert len(checks) == 2


def test_signed_url_uses_the_public_endpoint_and_expires():
    storage = Storage(make_config())
    url = urlsplit(storage.signed_url("library/u/originals/ab/abc.jpg", "DSC1.JPG", inline=False))
    query = parse_qs(url.query)
    assert (
        f"{url.scheme}://{url.netloc}{url.path}"
        == "http://s3.test/erclair-library/library/u/originals/ab/abc.jpg"
    )
    assert query["X-Amz-Expires"] == ["300"]
    assert query["response-content-disposition"] == [
        "attachment; filename=\"DSC1.JPG\"; filename*=UTF-8''DSC1.JPG"
    ]
    inline = parse_qs(urlsplit(storage.signed_url("k", "DSC1.JPG", inline=True)).query)
    assert inline["response-content-disposition"] == ["inline"]


@pytest.mark.parametrize(
    ("name", "header"),
    [
        ("DSC1.JPG", "attachment; filename=\"DSC1.JPG\"; filename*=UTF-8''DSC1.JPG"),
        (
            "Mariage Léa & Tom - JPEG.zip",
            'attachment; filename="Mariage Lea & Tom - JPEG.zip"; '
            "filename*=UTF-8''Mariage%20L%C3%A9a%20%26%20Tom%20-%20JPEG.zip",
        ),
        (
            'Say "cheese"\r\n.zip',
            "attachment; filename=\"Say cheese.zip\"; filename*=UTF-8''Say%20%22cheese%22.zip",
        ),
        ("📷.zip", "attachment; filename=\".zip\"; filename*=UTF-8''%F0%9F%93%B7.zip"),
        ("🎉", "attachment; filename=\"download\"; filename*=UTF-8''%F0%9F%8E%89"),
    ],
)
def test_attachment_names_keep_accents_and_never_break_the_header(name, header):
    assert attachment(name) == header


def test_album_archives_are_deleted_by_prefix(storage):
    storage.stub.add_response(
        "list_objects_v2",
        {"Contents": [obj("library/u/archives/a/f.zip")], "IsTruncated": False},
        {"Bucket": LIBRARY, "Prefix": "library/u/archives/a/"},
    )
    storage.stub.add_response(
        "delete_objects",
        {},
        {"Bucket": LIBRARY, "Delete": {"Objects": [{"Key": "library/u/archives/a/f.zip"}], "Quiet": True}},
    )
    assert storage.delete_album_archives("u", "a") == 1
