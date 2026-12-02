"""SFTPGo admin client against a scripted HTTP transport (no server)."""

import json
from dataclasses import replace

import pytest
import requests
from fakes import make_config

from erclair_api.config import Config
from erclair_api.integrations.sftpgo import SFTPGo, SFTPGoError


class Reply:
    def __init__(self, status: int, body=None):
        self.status_code = status
        self.ok = status < 400
        self.content = b"" if body is None else json.dumps(body).encode()
        self.text = self.content.decode()

    def json(self):
        return json.loads(self.content)


class Transport:
    """Stands in for requests.Session: records calls, answers from a script keyed by (method, path)."""

    def __init__(self, routes: dict[tuple[str, str], list[Reply]]):
        self.routes = routes
        self.calls: list[tuple[str, str, dict]] = []

    def _answer(self, method: str, url: str, kw: dict) -> Reply:
        path = url.removeprefix("http://sftpgo.test")
        self.calls.append((method, path, kw))
        replies = self.routes[(method, path)]
        return replies.pop(0) if len(replies) > 1 else replies[0]

    def get(self, url, **kw):
        if url.endswith("/healthz") and ("GET", "/healthz") not in self.routes:
            raise requests.ConnectionError("down")
        return self._answer("GET", url, kw)

    def request(self, method, url, **kw):
        return self._answer(method, url, kw)


TOKEN = ("GET", "/api/v2/token")


def client(routes, **config) -> tuple[SFTPGo, Transport]:
    sftpgo = SFTPGo(make_config(**config))
    transport = Transport({TOKEN: [Reply(200, {"access_token": "tok"})], **routes})
    sftpgo._http = transport
    return sftpgo, transport


def account(username: str, home: str | None = None, provider: int = 0) -> dict:
    return {
        "username": username,
        "additional_info": f"erclair:user:{username}-id",
        "home_dir": home or f"/srv/sftpgo/erclair/ingest/{username}",
        "filesystem": {"provider": provider},
    }


def test_sync_brings_accounts_back_to_their_folder_and_leaves_the_others():
    current = account("ana")
    # Made by a release that kept uploads in a bucket: SFTPGo gave it a home it did not use
    elsewhere = account("ben", home="/srv/sftpgo/data/ben", provider=1)
    moved = account("eve", home="/srv/elsewhere/ingest/eve")
    foreign = {"username": "someone", "additional_info": "", "filesystem": {"provider": 0}}
    neighbour = account("zoe", home="/srv/other-instance/ingest/zoe")  # not in this database
    sftpgo, transport = client(
        {
            ("GET", "/api/v2/users"): [Reply(200, [current, elsewhere, moved, foreign, neighbour])],
            ("PUT", "/api/v2/users/ben"): [Reply(200)],
            ("PUT", "/api/v2/users/eve"): [Reply(200)],
        }
    )
    assert sftpgo.sync_folders({"ana-id", "ben-id", "eve-id"}) == ["ben", "eve"]
    puts = {c[1]: c[2]["json"] for c in transport.calls if c[0] == "PUT"}
    assert set(puts) == {"/api/v2/users/ben", "/api/v2/users/eve"}
    ben = puts["/api/v2/users/ben"]
    assert ben["home_dir"] == "/srv/sftpgo/erclair/ingest/ben" and ben["filesystem"] == {"provider": 0}
    assert ben["additional_info"] == elsewhere["additional_info"]  # the rest of the account stays


def test_sync_is_a_no_op_once_everything_is_in_place():
    sftpgo, transport = client({("GET", "/api/v2/users"): [Reply(200, [account("ana"), account("ben")])]})
    assert sftpgo.sync_folders({"ana-id", "ben-id"}) == []
    assert not [c for c in transport.calls if c[0] == "PUT"]


SERVICE = "/api/v2/users/erclair-service"


def test_the_service_account_sees_the_whole_ingest_area_over_http_only():
    sftpgo, transport = client({("GET", SERVICE): [Reply(404)], ("POST", "/api/v2/users"): [Reply(201)]})
    sftpgo.ensure_service_account()
    body = transport.calls[-1][2]["json"]
    assert (body["username"], body["password"]) == ("erclair-service", "service-pass")
    assert body["filters"]["denied_protocols"] == ["SSH", "FTP", "DAV"]
    assert "upload" not in body["permissions"]["/"]
    assert body["home_dir"] == "/srv/sftpgo/erclair" and body["filesystem"] == {"provider": 0}


def test_the_service_account_is_realigned_but_no_other_account_is_taken():
    current = {"username": "erclair-service", "additional_info": "erclair:service", "id": 4}
    sftpgo, transport = client({("GET", SERVICE): [Reply(200, current)], ("PUT", SERVICE): [Reply(200)]})
    sftpgo.ensure_service_account()
    body = transport.calls[-1][2]["json"]
    assert body["id"] == 4 and body["password"] == "service-pass"

    someone = {"username": "erclair-service", "additional_info": "erclair:user:1"}
    sftpgo, transport = client({("GET", SERVICE): [Reply(200, someone)]})
    with pytest.raises(SFTPGoError, match="not the service account"):
        sftpgo.ensure_service_account()
    assert not [c for c in transport.calls if c[0] in ("PUT", "POST")]


def test_token_is_fetched_once_with_basic_auth_and_cached():
    sftpgo, transport = client({("GET", "/api/v2/users/lea"): [Reply(200, {"username": "lea"})]})
    sftpgo.get_user("lea")
    sftpgo.get_user("lea")
    token_calls = [c for c in transport.calls if c[:2] == TOKEN]
    assert len(token_calls) == 1 and token_calls[0][2]["auth"] == ("admin", "admin-pass")


def test_token_is_renewed_before_it_expires(monkeypatch):
    sftpgo, transport = client({("GET", "/api/v2/users/lea"): [Reply(200, {})]})
    sftpgo.get_user("lea")
    sftpgo._token_exp = 0  # expired
    sftpgo.get_user("lea")
    assert sum(1 for c in transport.calls if c[:2] == TOKEN) == 2


def test_bad_admin_credentials_raise():
    sftpgo, _ = client({TOKEN: [Reply(401, {"error": "nope"})]})
    with pytest.raises(SFTPGoError) as e:
        sftpgo.list_users()
    assert e.value.status == 401


def test_missing_user_is_none_other_errors_raise():
    sftpgo, _ = client({("GET", "/api/v2/users/ghost"): [Reply(404, {"error": "not found"})]})
    assert sftpgo.get_user("ghost") is None
    sftpgo, _ = client({("GET", "/api/v2/users/lea"): [Reply(500, {"message": "boom"})]})
    with pytest.raises(SFTPGoError, match="SFTPGo 500: boom"):
        sftpgo.get_user("lea")


def test_list_users_follows_pages():
    first = [{"username": f"u{i}"} for i in range(500)]
    sftpgo, transport = client(
        {("GET", "/api/v2/users"): [Reply(200, first), Reply(200, [{"username": "last"}])]}
    )
    users = sftpgo.list_users()
    assert len(users) == 501 and "last" in users
    offsets = [c[2]["params"]["offset"] for c in transport.calls if c[:2] == ("GET", "/api/v2/users")]
    assert offsets == [0, 500]


@pytest.mark.parametrize(
    "call, change",
    [
        (lambda s: s.set_password("lea", "new-pass"), {"password": "new-pass"}),
        (lambda s: s.set_enabled("lea", False), {"status": 0}),
        (lambda s: s.set_enabled("lea", True), {"status": 1}),
    ],
)
def test_updates_keep_the_rest_of_the_account(call, change):
    current = {"username": "lea", "status": 1, "filters": {"denied_protocols": ["SSH"]}}
    sftpgo, transport = client(
        {("GET", "/api/v2/users/lea"): [Reply(200, current)], ("PUT", "/api/v2/users/lea"): [Reply(200)]}
    )
    call(sftpgo)
    assert transport.calls[-1][2]["json"] == {**current, **change}


def test_update_of_a_missing_user_raises():
    sftpgo, _ = client({("GET", "/api/v2/users/ghost"): [Reply(404)]})
    with pytest.raises(SFTPGoError) as e:
        sftpgo.set_enabled("ghost", False)
    assert e.value.status == 404


def test_delete_is_idempotent():
    sftpgo, _ = client({("DELETE", "/api/v2/users/ghost"): [Reply(404, {"error": "not found"})]})
    sftpgo.delete_user("ghost")
    sftpgo, _ = client({("DELETE", "/api/v2/users/lea"): [Reply(403, {"error": "denied"})]})
    with pytest.raises(SFTPGoError):
        sftpgo.delete_user("lea")


def test_health():
    sftpgo, _ = client({("GET", "/healthz"): [Reply(200)]})
    assert sftpgo.health() is True
    sftpgo, _ = client({})
    assert sftpgo.health() is False  # connection refused


def status(*bindings: dict, active: bool = True) -> Reply:
    return Reply(200, {"ftp": {"is_active": active, "bindings": list(bindings) or None}})


@pytest.mark.parametrize(
    ("tls_mode", "protocol"), [(0, "ftp"), (1, "ftps"), (2, "ftps_implicit"), (None, "ftp")]
)
def test_ftp_protocol_follows_the_tls_mode_of_sftpgos_ftp_binding(tls_mode, protocol):
    binding = {"port": 2121} if tls_mode is None else {"port": 2121, "tls_mode": tls_mode}
    sftpgo, _ = client({("GET", "/api/v2/status"): [status(binding)]})
    assert sftpgo.ftp_protocol() == protocol


def test_ftp_protocol_reads_the_binding_on_the_public_port_else_the_first():
    on_port = {"port": 2121, "tls_mode": 1}
    sftpgo, _ = client({("GET", "/api/v2/status"): [status({"port": 21, "tls_mode": 0}, on_port)]})
    assert sftpgo.ftp_protocol() == "ftps"  # make_config: public port 2121
    sftpgo, _ = client({("GET", "/api/v2/status"): [status({"port": 990, "tls_mode": 2}, {"port": 21})]})
    assert sftpgo.ftp_protocol() == "ftps_implicit"  # public port mapped to another one


@pytest.mark.parametrize(
    "reply",
    [
        status({"port": 2121, "tls_mode": 1}, active=False),
        status(),
        Reply(200, {}),
        Reply(200, {"ftp": None}),
    ],
)
def test_ftp_protocol_is_unknown_without_an_active_ftp_service(reply):
    sftpgo, _ = client({("GET", "/api/v2/status"): [reply]})
    assert sftpgo.ftp_protocol() is None


def test_ftp_protocol_is_kept_a_minute_but_a_failure_is_not(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr("erclair_api.integrations.sftpgo.time.monotonic", lambda: now[0])
    sftpgo, transport = client(
        {
            ("GET", "/api/v2/status"): [
                Reply(403, {"error": "no view_status"}),
                status({"port": 2121, "tls_mode": 1}),
            ]
        }
    )
    assert sftpgo.ftp_protocol() is None  # SFTPGo refused: no guess, and asked again next time
    assert sftpgo.ftp_protocol() == "ftps"
    now[0] += 59
    assert sftpgo.ftp_protocol() == "ftps"
    assert len([c for c in transport.calls if c[1] == "/api/v2/status"]) == 2
    now[0] += 2
    sftpgo.ftp_protocol()
    assert len([c for c in transport.calls if c[1] == "/api/v2/status"]) == 3


def test_ftp_protocol_is_unknown_when_sftpgo_is_unreachable():
    sftpgo, transport = client({})

    def down(*_args, **_kw):
        raise requests.ConnectionError("down")

    transport.request = down
    assert sftpgo.ftp_protocol() is None


def test_config_from_env(monkeypatch):
    for name, value in {
        "API_DATABASE_URL": "postgresql://db",
        "API_SFTPGO_ADMIN_USER": "admin",
        "API_SFTPGO_ADMIN_PASSWORD": "pw",
        "API_SFTPGO_SERVICE_PASSWORD": "service-pass",
        "API_S3_ACCESS_KEY_ID": "key",
        "API_S3_SECRET_ACCESS_KEY": "secret",
        "API_COOKIE_SECURE": "TRUE",
        "API_ADMIN_LOGIN": " Admin ",
        "API_ADMIN_EMAIL": " Admin@erclair.Local ",
    }.items():
        monkeypatch.setenv(name, value)
    cfg = Config.from_env()
    assert cfg.cookie_secure is True and (cfg.admin_login, cfg.admin_email) == (
        "admin",
        "admin@erclair.local",
    )
    assert cfg.ftp_public_port == 2121 and cfg.session_days == 30
    assert cfg.s3_library_bucket == "erclair-library"  # defaults
    assert (cfg.sftpgo_data_dir, cfg.sftpgo_service_user) == ("/srv/sftpgo/erclair", "erclair-service")
    assert (
        replace(cfg, s3_library_bucket="other").s3_library_bucket == "other"
    )  # frozen dataclass, copied not mutated

    monkeypatch.delenv("API_S3_SECRET_ACCESS_KEY")
    with pytest.raises(RuntimeError, match="API_S3_SECRET_ACCESS_KEY"):
        Config.from_env()


def test_the_data_directory_has_no_trailing_slash(monkeypatch):
    for name in (
        "API_DATABASE_URL",
        "API_SFTPGO_ADMIN_USER",
        "API_SFTPGO_ADMIN_PASSWORD",
        "API_SFTPGO_SERVICE_PASSWORD",
        "API_S3_ACCESS_KEY_ID",
        "API_S3_SECRET_ACCESS_KEY",
    ):
        monkeypatch.setenv(name, "x")
    monkeypatch.setenv("API_SFTPGO_DATA_DIR", "/data/uploads/")
    assert SFTPGo(Config.from_env())._folder("ingest/lea")["home_dir"] == "/data/uploads/ingest/lea"
