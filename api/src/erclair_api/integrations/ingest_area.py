"""What cameras uploaded and the worker has not taken yet, seen through SFTPGo's HTTP API.

The API only lists a photographer's pending files, wipes them when the account goes, and reports whether the area
answers. It signs in with the service account (see sftpgo.py), which it creates again when SFTPGo refuses it (an
API started before SFTPGo, a changed password).

Layout, shared with the worker (erclair_worker/ingest_area.py):
  /ingest/<ftp_username>/…                          written by the camera
  /processing/<ftp_username>/<epoch>~<ftp path>     claimed by the worker, `%` and `/` of the path escaped
A file still being sent is `.sftpgo-upload.<id>.<name>` in the camera's folder: not listed until it gets its name.
"""

import logging
import threading
import time
from datetime import UTC, datetime
from urllib.parse import unquote

import requests

from ..config import Config
from ..observability import metrics
from .sftpgo import SFTPGo, SFTPGoError

log = logging.getLogger("erclair_api")

HEALTH_TTL = 60  # seconds a check is reused: the health endpoint is public and polled
TOKEN_TTL = 15 * 60  # SFTPGo's tokens last 20 minutes
PARTIAL_PREFIX = ".sftpgo-upload."  # SFTPGo's name for a file being sent; the worker skips it too
DIRECTORY = 1 << 31  # the directory bit of a listing's `mode`


def parse_claim_name(name: str) -> tuple[datetime, str] | None:
    """(upload time, path in the photographer's folder) of a file the worker claimed, else None."""
    stamp, separator, escaped = name.partition("~")
    if not separator or not stamp.isdigit() or not escaped:
        return None
    return datetime.fromtimestamp(int(stamp), UTC), unquote(escaped)


class IngestArea:
    def __init__(self, config: Config, sftpgo: SFTPGo):
        self.cfg = config
        self.sftpgo = sftpgo
        self._http = requests.Session()
        self._token: str | None = None
        self._token_at = 0.0
        self._lock = threading.Lock()
        self._health = ""
        self._checked_at = 0.0
        self._health_lock = threading.Lock()

    # -- plumbing ------------------------------------------------------------
    def _sign_in(self, timeout: float) -> requests.Response:
        return self._http.get(
            f"{self.cfg.sftpgo_url}/api/v2/user/token",
            auth=(self.cfg.sftpgo_service_user, self.cfg.sftpgo_service_password),
            timeout=timeout,
        )

    def _bearer(self, timeout: float) -> str:
        with self._lock:
            if self._token is None or time.monotonic() - self._token_at > TOKEN_TTL:
                r = self._sign_in(timeout)
                if r.status_code == 401:  # no account yet, or another password: make it right, once
                    self.sftpgo.ensure_service_account()
                    r = self._sign_in(timeout)
                if r.status_code != 200:
                    raise SFTPGoError(r.status_code, "the service account cannot sign in")
                self._token = r.json()["access_token"]
                self._token_at = time.monotonic()
            return self._token

    def _req(self, method: str, endpoint: str, params: dict, timeout: float = 30) -> requests.Response:
        """One call to the user API; 404 is the caller's, other refusals raise."""
        for attempt in (1, 2):
            bearer = self._bearer(timeout)
            started = time.perf_counter()
            try:
                r = self._http.request(
                    method,
                    f"{self.cfg.sftpgo_url}/api/v2/user/{endpoint}",
                    headers={"Authorization": f"Bearer {bearer}"},
                    params=params,
                    timeout=timeout,
                )
            except requests.RequestException:
                metrics.SFTPGO_REQUESTS.labels(method, "error").inc()
                raise
            finally:
                metrics.SFTPGO_DURATION.labels(method).observe(time.perf_counter() - started)
            metrics.SFTPGO_REQUESTS.labels(method, str(r.status_code)).inc()
            if r.status_code != 401 or attempt == 2:
                break
            self._token = None
        if r.status_code >= 400 and r.status_code != 404:
            raise SFTPGoError(r.status_code, r.text)
        return r

    def _list(self, directory: str) -> list[dict]:
        r = self._req("GET", "dirs", {"path": directory})
        return [] if r.status_code == 404 else r.json() or []

    # -- the area ------------------------------------------------------------
    def pending(self, ftp_username: str, limit: int = 50) -> list[dict]:
        """Files the camera uploaded that the worker has not consumed yet, newest first."""
        out: list[dict] = []
        folders = [""]
        while folders:
            folder = folders.pop()
            for entry in self._list(f"/ingest/{ftp_username}{folder}"):
                path = f"{folder}/{entry['name']}"
                if entry["mode"] & DIRECTORY:
                    folders.append(path)
                elif not entry["name"].startswith(PARTIAL_PREFIX):
                    out.append(self._file(path[1:], entry, datetime.fromisoformat(entry["last_modified"])))
        for entry in self._list(f"/processing/{ftp_username}"):
            if claim := parse_claim_name(entry["name"]):
                out.append(self._file(claim[1], entry, claim[0]))
        out.sort(key=lambda o: o["uploaded_at"], reverse=True)
        return out[:limit]

    @staticmethod
    def _file(path: str, entry: dict, uploaded_at: datetime) -> dict:
        # `size` is omitted for an empty file
        return {"path": path, "size_bytes": entry.get("size", 0), "uploaded_at": uploaded_at.isoformat()}

    def delete(self, ftp_username: str) -> None:
        """Delete what a photographer's camera uploaded and the worker has not taken yet (their account is going)."""
        for area in ("ingest", "processing"):  # recursive; a missing folder is fine
            self._req("DELETE", "dirs", {"path": f"/{area}/{ftp_username}"}, timeout=120)

    def check(self) -> str:
        """`ok`, `access_denied` or `unreachable`: signs in and lists the area's root, nothing written."""
        try:
            self._req("GET", "dirs", {"path": "/"}, timeout=3)
        except SFTPGoError as e:
            log.warning("ingest area: %s", e)
            return "access_denied" if e.status in (401, 403, 409) else "unreachable"
        except requests.RequestException as e:
            log.warning("ingest area: unreachable (%s)", type(e).__name__)
            return "unreachable"
        return "ok"

    def health(self) -> str:
        """`check`, at most once per `HEALTH_TTL`."""
        with self._health_lock:
            if not self._health or time.monotonic() - self._checked_at >= HEALTH_TTL:
                self._health = self.check()
                self._checked_at = time.monotonic()
            return self._health
