"""Test doubles: a complete offline Config, and in-memory stand-ins for SFTPGo and S3.

The fakes expose the same public methods as the real clients and record what the API asked
for, so tests can assert on side effects (FTP account created, files wiped…). The real
clients have their own unit tests (unit/test_sftpgo.py, unit/test_ingest_area.py, unit/test_storage.py) and run for real
in the e2e suite (e2e/).
"""

from datetime import UTC, datetime
from urllib.parse import quote

from erclair_api.config import Config
from erclair_api.integrations.sftpgo import PERMISSIONS, SFTPGoError
from erclair_api.integrations.storage import attachment


def make_config(**overrides) -> Config:
    """A complete Config pointing at unroutable services (nothing here may hit the network)."""
    values = {
        "database_url": "postgresql://unused",
        "secret_key": "test",
        "cookie_secure": False,
        "session_days": 30,
        "sftpgo_url": "http://sftpgo.test",
        "sftpgo_admin_user": "admin",
        "sftpgo_admin_password": "admin-pass",
        "sftpgo_data_dir": "/srv/sftpgo/erclair",
        "sftpgo_service_user": "erclair-service",
        "sftpgo_service_password": "service-pass",
        "s3_endpoint": "http://s3.test",
        "s3_public_endpoint": "http://s3.test",
        "s3_region": "us-east-1",
        "s3_access_key_id": "key",
        "s3_secret_access_key": "secret",
        "s3_library_bucket": "erclair-library",
        "ftp_public_host": "127.0.0.1",
        "ftp_public_port": 2121,
        "admin_login": "",
        "admin_email": "",
        "admin_password": "",
        "metrics_port": 0,
        "otlp_endpoint": "",
        "swagger_api_enabled": False,
    }
    return Config(**{**values, **overrides})


class FakeSFTPGo:
    def __init__(self) -> None:
        self.users: dict[str, dict] = {}
        self.synced: list[str] = []  # what `sync_folders` reports having changed
        self.synced_ids: set[str] = set()  # the app users it was asked about
        self.service_ensured = 0
        self.protocol: str | None = "ftp"  # what `ftp_protocol` reads from SFTPGo's status

    def create_user(self, username: str, password: str, app_user_id: str) -> dict:
        if username in self.users:
            raise SFTPGoError(409, "user already exists")
        self.users[username] = {
            "username": username,
            "password": password,
            "status": 1,
            "additional_info": f"erclair:user:{app_user_id}",
            "permissions": {"/": PERMISSIONS},
            "home_dir": f"/srv/sftpgo/erclair/ingest/{username}",
            "filesystem": {"provider": 0},
            "filters": {"denied_protocols": ["SSH", "HTTP", "DAV"]},
            "last_login": 0,
            "used_quota_size": 0,
            "used_quota_files": 0,
        }
        return self.users[username]

    def get_user(self, username: str) -> dict | None:
        return self.users.get(username)

    def list_users(self) -> dict[str, dict]:
        return dict(self.users)

    def sync_folders(self, app_user_ids: set[str]) -> list[str]:
        self.synced_ids = app_user_ids
        return self.synced

    def ensure_service_account(self) -> None:
        self.service_ensured += 1

    def ftp_protocol(self) -> str | None:
        return self.protocol

    def set_password(self, username: str, password: str) -> None:
        self._existing(username)["password"] = password

    def set_enabled(self, username: str, enabled: bool) -> None:
        self._existing(username)["status"] = 1 if enabled else 0

    def delete_user(self, username: str) -> None:
        self.users.pop(username, None)

    def health(self) -> bool:
        return True

    def _existing(self, username: str) -> dict:
        if username not in self.users:
            raise SFTPGoError(404, f"user {username} not found")
        return self.users[username]


class FakeIngestArea:
    def __init__(self) -> None:
        self.files: dict[str, int] = {}  # "<ftp username>/<path>" -> size
        self.deleted: list[str] = []
        self.state = "ok"  # what `check` and `health` report

    def pending(self, ftp_username: str, limit: int = 50) -> list[dict]:
        prefix = f"{ftp_username}/"
        uploaded_at = datetime(2026, 11, 17, 10, 0, tzinfo=UTC).isoformat()
        return [
            {"path": key[len(prefix) :], "size_bytes": size, "uploaded_at": uploaded_at}
            for key, size in sorted(self.files.items())
            if key.startswith(prefix)
        ][:limit]

    def delete(self, ftp_username: str) -> None:
        self.deleted.append(ftp_username)
        for key in [k for k in self.files if k.startswith(f"{ftp_username}/")]:
            del self.files[key]

    def check(self) -> str:
        return self.state

    def health(self) -> str:
        return self.state


class FakeStorage:
    PUBLIC = "https://s3.example.test/erclair-test"

    def __init__(self) -> None:
        self.objects: dict[str, int] = {}  # key -> size
        self.deleted_prefixes: list[str] = []
        self.deleted_keys: list[str] = []
        self.state = "ok"  # what `check` and `health` report
        self.refused: set[str] = set()  # objects S3 does not let go

    def check(self) -> str:
        return self.state

    def health(self) -> str:
        return self.state

    def delete_library(self, user_id: str) -> int:
        return self._delete_prefix(f"library/{user_id}/")

    def delete_album_archives(self, user_id: str, album_id: str) -> int:
        return self._delete_prefix(f"library/{user_id}/archives/{album_id}/")

    def _delete_prefix(self, prefix: str) -> int:
        self.deleted_prefixes.append(prefix)
        doomed = [k for k in self.objects if k.startswith(prefix)]
        for key in doomed:
            del self.objects[key]
        return len(doomed)

    def delete_keys(self, keys: list[str]) -> None:
        self.deleted_keys.extend(keys)
        for key in keys:
            self.objects.pop(key, None)

    def try_delete(self, keys: list[str]) -> set[str]:
        assert len(keys) <= 1000  # the S3 maximum
        self.delete_keys([k for k in keys if k not in self.refused])
        return self.refused & set(keys)

    def list_archives(self, user_id: str, album_id: str) -> list[str]:
        prefix = f"library/{user_id}/archives/{album_id}/"
        return [k for k in self.objects if k.startswith(prefix)]

    def put(self, key: str, body: bytes, content_type: str) -> None:
        self.objects[key] = len(body)

    def open(self, key: str):
        return iter([b"\xff\xd8\xff\xe0original"]), 12, "image/jpeg"

    def signed_url(self, key: str, filename: str, inline: bool, expires: int = 300) -> str:
        disposition = "inline" if inline else attachment(filename)
        return f"{self.PUBLIC}/{key}?disposition={quote(disposition)}&expires={expires}"


def tiny_jpeg(width: int = 512, height: int = 512, marker: int = 0xC0) -> bytes:
    """Just enough of a JPEG (SOI, APP0, frame header, scan start) for the avatar checks."""
    app0 = b"\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sof = (
        bytes([0xFF, marker])
        + b"\x00\x11\x08"
        + height.to_bytes(2, "big")
        + width.to_bytes(2, "big")
        + b"\x03"
        + b"\x00" * 9
    )
    return b"\xff\xd8" + app0 + sof + b"\xff\xda\x00\x02" + b"\x00" * 16
