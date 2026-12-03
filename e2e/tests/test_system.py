"""Admin system page: the real API and worker report their version and configuration."""

import os

from stack import Api, wait_for


def test_api_and_worker_report_themselves_without_secrets(admin: Api, admin_credentials):
    def worker_online():
        data = admin.json_call("GET", "/admin/system")
        return data if any(w["online"] for w in data["workers"]) else None

    data = wait_for(worker_online, "a worker reporting itself online", timeout=60)
    worker = next(w for w in data["workers"] if w["online"])
    assert data["api"]["version"] == worker["version"]  # one build, one version

    api_config = {e["name"]: e for e in data["api"]["config"]}
    worker_config = {e["name"]: e for e in worker["config"]}
    # Same service account and same library on both sides
    service, library = os.environ["E2E_SFTPGO_SERVICE_USER"], os.environ["E2E_S3_LIBRARY_BUCKET"]
    assert (
        api_config["API_SFTPGO_SERVICE_USER"]["value"]
        == worker_config["WORKER_SFTPGO_USER"]["value"]
        == service
    )
    assert (
        api_config["API_S3_LIBRARY_BUCKET"]["value"]
        == worker_config["WORKER_S3_LIBRARY_BUCKET"]["value"]
        == library
    )
    assert worker_config["exiftool"]["value"]  # installed in the worker image
    secret = api_config["API_S3_SECRET_ACCESS_KEY"]
    assert secret["value"] is None and secret["set"] is True

    body = admin.get("/admin/system").text
    for secret in (
        os.environ["API_S3_SECRET_ACCESS_KEY"],
        os.environ["API_SFTPGO_SERVICE_PASSWORD"],
        admin_credentials.password,
    ):
        assert secret not in body


def test_closed_to_photographers(photographer):
    assert photographer.api.get("/admin/system").status_code == 403
