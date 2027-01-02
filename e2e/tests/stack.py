"""Talk to a running stack the way its real clients do: the browser's API (through the Next.js
`/api` rewrite), a camera over FTP, S3 for the library, and SFTPGo's HTTP API for what no API shows (quarantine)."""

import contextlib
import ftplib
import importlib.util
import io
import os
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
PHOTOS = ROOT / "scripts" / "samples"
# Landscape photos (1600 px wide): the gallery tests rely on it. The portrait one is in `unique_portrait_jpeg`.
SAMPLES = [
    PHOTOS / "asia" / f"asia-{name}.jpg" for name in ("02-skyline", "03-crossing", "05-beach", "07-night")
]

WEB_URL = os.environ.get("E2E_WEB_URL", "http://localhost:3001").rstrip("/")
FTP_HOST = os.environ.get("API_FTP_PUBLIC_HOST", "127.0.0.1")
FTP_PORT = int(os.environ.get("API_FTP_PUBLIC_PORT", "2121"))
CAMERA_FOLDER = "DCIM/100MSDCF"  # DCF layout, as on camera cards
# The worker takes a photo once it has settled (0.5 s under make e2e, 2 s by default): ready in a few seconds.
INGEST_TIMEOUT = float(os.environ.get("E2E_INGEST_TIMEOUT", "60"))


def wait_for[T](probe: Callable[[], T], what: str, timeout: float = INGEST_TIMEOUT, every: float = 1) -> T:
    """Poll `probe` until it returns something truthy."""
    deadline = time.monotonic() + timeout
    while True:
        result = probe()
        if result:
            return result
        if time.monotonic() > deadline:
            raise AssertionError(f"timed out after {timeout:.0f}s waiting for {what}")
        time.sleep(every)


MAILPIT = os.environ.get("E2E_MAILPIT_URL", "http://localhost:8025").rstrip("/")


def message_to(address: str) -> str:
    """The text of the message this address received (Mailpit keeps what the instance sends)."""

    def received():
        r = requests.get(f"{MAILPIT}/api/v1/search", params={"query": f'to:"{address}"'}, timeout=10)
        r.raise_for_status()
        return r.json()["messages"]

    [message] = wait_for(received, f"the e-mail to {address}", timeout=20)
    r = requests.get(f"{MAILPIT}/api/v1/message/{message['ID']}", timeout=10)
    r.raise_for_status()
    return r.json()["Text"]


@dataclass(frozen=True)
class Credentials:
    """Email and password; the password never shows up in reprs, tracebacks or logs."""

    login: str
    password: str = field(repr=False)


class Api(requests.Session):
    """JSON client for `/api/*` with its own cookie jar, like one browser."""

    def request(self, method, url, *args, **kwargs):
        return super().request(method, f"{WEB_URL}/api{url}", *args, timeout=15, **kwargs)

    def json_call(self, method: str, path: str, body: dict | None = None, expect: int = 200) -> dict:
        r = self.request(method, path, json=body) if body is not None else self.request(method, path)
        assert r.status_code == expect, f"{method} {path}: {r.status_code} {r.text[:300]}"
        return r.json() if r.content else {}

    @classmethod
    def login(cls, credentials: Credentials) -> Api:
        api = cls()
        r = api.post("/auth/login", json={"login": credentials.login, "password": credentials.password})
        assert r.status_code == 200, f"sign-in as {credentials.login} failed: {r.status_code} {r.text[:200]}"
        return api


# -- camera ------------------------------------------------------------------------


def unique_jpeg(index: int = 0) -> bytes:
    """A real sample photo with random trailing bytes: a new file (new sha256) on every call."""
    return SAMPLES[index % len(SAMPLES)].read_bytes() + uuid.uuid4().bytes


def unique_portrait_jpeg() -> bytes:
    """A real portrait sample (1067x1600) with random trailing bytes: a new file on every call."""
    return (PHOTOS / "velo" / "velo-01-relay.jpg").read_bytes() + uuid.uuid4().bytes


def fake_raw(brand: str = "sony") -> bytes:
    """A TIFF-based RAW embedding a sample JPEG as preview (scripts/fake_raw.py, as `make camera`)."""
    spec = importlib.util.spec_from_file_location("fake_raw", ROOT / "scripts" / "fake_raw.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build(SAMPLES[0].read_bytes(), brand) + uuid.uuid4().bytes


class Camera:
    """An FTP client behaving like a camera body: passive mode, DCF folders, plain FTP."""

    def __init__(self, username: str, password: str):
        self.username, self.password = username, password

    def connect(self) -> ftplib.FTP:
        ftp = ftplib.FTP()
        ftp.connect(FTP_HOST, FTP_PORT, timeout=15)
        try:
            ftp.login(self.username, self.password)
        except BaseException:
            ftp.close()
            raise
        return ftp

    def upload(self, files: dict[str, bytes], folder: str = CAMERA_FOLDER) -> None:
        with self.connect() as ftp:
            for part in folder.split("/"):
                with contextlib.suppress(ftplib.error_perm):  # already there
                    ftp.mkd(part)
                ftp.cwd(part)
            for name, data in files.items():
                ftp.storbinary(f"STOR {name}", io.BytesIO(data))

    def can_log_in(self) -> bool:
        try:
            self.connect().quit()
        except ftplib.error_perm as e:  # 530 Login incorrect / account disabled
            assert str(e).startswith("530"), e
            return False
        return True


# -- ingest area ---------------------------------------------------------------------


class IngestArea:
    """What cameras uploaded, seen as the apps see it: SFTPGo's HTTP API, signed in with the service account."""

    def __init__(self, url: str, credentials: Credentials):
        self.url = f"{url.rstrip('/')}/api/v2/user"
        r = requests.get(f"{self.url}/token", auth=(credentials.login, credentials.password), timeout=15)
        assert r.status_code == 200, f"the service account cannot sign in to SFTPGo: {r.status_code}"
        self.headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    def names(self, folder: str) -> list[str]:
        r = requests.get(f"{self.url}/dirs", headers=self.headers, params={"path": folder}, timeout=15)
        if r.status_code == 404:
            return []
        assert r.status_code == 200, f"listing {folder}: {r.status_code}"
        return [entry["name"] for entry in r.json()]

    def exists(self, path: str) -> bool:
        folder, _, name = path.rpartition("/")
        return name in self.names(folder)

    def delete(self, path: str) -> None:
        r = requests.delete(f"{self.url}/files", headers=self.headers, params={"path": path}, timeout=15)
        assert r.status_code in (200, 404), f"deleting {path}: {r.status_code}"


# -- photographers -------------------------------------------------------------------


@dataclass
class Photographer:
    id: str
    name: str
    login: str
    ftp_username: str
    web_password: str = field(repr=False)
    ftp_password: str = field(repr=False)
    api: Api = field(repr=False)

    @property
    def credentials(self) -> Credentials:
        return Credentials(self.login, self.web_password)

    @property
    def camera(self) -> Camera:
        return Camera(self.ftp_username, self.ftp_password)

    def roll(self) -> list[dict]:
        return self.api.json_call("GET", "/me/albums/roll?limit=200")["photos"]

    def wait_for_photos(self, count: int, album: str = "roll") -> list[dict]:
        """Photos of `album` once `count` of them are processed (ready or failed) and ingest is empty."""

        def done():
            photos = self.api.json_call("GET", f"/me/albums/{album}?limit=200")["photos"]
            pending = self.api.json_call("GET", "/me/space")["pending"]
            processed = [p for p in photos if p["status"] != "processing"]
            return photos if len(processed) >= count and not pending else None

        return wait_for(done, f"{count} processed photo(s) in {album} for {self.ftp_username}")
