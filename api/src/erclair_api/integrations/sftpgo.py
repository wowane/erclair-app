"""Minimal client for the SFTPGo admin API (https://sftpgo.com/rest-api).

SFTPGo is the FTP server. Each photographer gets one SFTPGo user whose home is
`ingest/<ftp_username>/` in the ingest area: SFTPGo enforces the chroot, the camera can never see or
write outside of it. The ingest area sits on SFTPGo's disk: SFTPGo has no access to the library (what the app
serves, on S3). A *service account*, rooted above those folders and limited to
HTTP, gives the API (integrations/ingest_area.py) and the worker their access to the files.
"""

import threading
import time
from typing import Any

import requests

from ..config import Config
from ..observability import metrics

# File types are NOT filtered here: SFTPGo applies file patterns to directory
# names too, which would block the camera from creating e.g. `100MSDCF/`.
# The worker validates every file by its magic bytes and quarantines the rest.
PERMISSIONS = ["list", "download", "upload", "overwrite", "create_dirs", "rename", "delete"]
# The service account reads, moves and deletes what cameras sent: it never uploads.
SERVICE_PERMISSIONS = ["list", "download", "overwrite", "create_dirs", "rename", "delete"]
SERVICE_MARK = "erclair:service"

# What a camera must choose, from the `tls_mode` of SFTPGo's FTP binding. `0` is clear FTP, with explicit TLS
# optional when a certificate is set: plain FTP always works there, so that is what photographers are told.
PROTOCOLS = {0: "ftp", 1: "ftps", 2: "ftps_implicit"}
STATUS_TTL = 60.0  # seconds: SFTPGo's bindings only change when it restarts


class SFTPGoError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(f"SFTPGo {status}: {message}")
        self.status = status


class SFTPGo:
    def __init__(self, config: Config):
        self.cfg = config
        self._token: str | None = None
        self._token_exp = 0.0
        self._lock = threading.Lock()
        self._http = requests.Session()
        self._protocol: tuple[float, str | None] | None = None  # (read at, protocol)

    # -- plumbing ------------------------------------------------------------
    def _bearer(self) -> str:
        with self._lock:
            if not self._token or time.time() > self._token_exp - 60:
                r = self._http.get(
                    f"{self.cfg.sftpgo_url}/api/v2/token",
                    auth=(self.cfg.sftpgo_admin_user, self.cfg.sftpgo_admin_password),
                    timeout=10,
                )
                if r.status_code != 200:
                    raise SFTPGoError(r.status_code, r.text)
                self._token = r.json()["access_token"]
                self._token_exp = time.time() + 15 * 60
            return self._token

    def _req(self, method: str, path: str, **kw) -> Any:
        started = time.perf_counter()
        try:
            r = self._http.request(
                method,
                f"{self.cfg.sftpgo_url}/api/v2{path}",
                headers={"Authorization": f"Bearer {self._bearer()}"},
                timeout=10,
                **kw,
            )
        except requests.RequestException:
            metrics.SFTPGO_REQUESTS.labels(method, "error").inc()
            raise
        finally:
            metrics.SFTPGO_DURATION.labels(method).observe(time.perf_counter() - started)
        metrics.SFTPGO_REQUESTS.labels(method, str(r.status_code)).inc()
        if r.status_code >= 400:
            try:
                msg = r.json().get("error") or r.json().get("message") or r.text
            except ValueError:
                msg = r.text
            raise SFTPGoError(r.status_code, msg)
        return r.json() if r.content else None

    # -- folders -------------------------------------------------------------
    def _folder(self, folder: str) -> dict:
        """The account fields that root it at `folder` of the ingest area ("" = all of it), on SFTPGo's disk."""
        home = f"{self.cfg.sftpgo_data_dir}/{folder}".rstrip("/")
        return {"home_dir": home, "filesystem": {"provider": 0}}  # 0: the local filesystem

    def _is_in_place(self, user: dict) -> bool:
        """Whether a camera's account writes where the worker looks."""
        want = self._folder(f"ingest/{user['username']}")
        provider = (user.get("filesystem") or {}).get("provider", 0)
        return provider == want["filesystem"]["provider"] and user.get("home_dir") == want["home_dir"]

    def sync_folders(self, app_user_ids: set[str]) -> list[str]:
        """Point the FTP accounts of these users at their folder of the ingest area.

        An account made with another `API_SFTPGO_DATA_DIR`, or by a release that kept uploads elsewhere, still writes
        to its old place: this brings it back. Accounts of other applications, or of another erclair instance on the
        same SFTPGo, are left alone. Returns the usernames changed.
        """
        ours = {f"erclair:user:{user_id}" for user_id in app_user_ids}
        changed = []
        for username, user in self.list_users().items():
            if user.get("additional_info") not in ours or self._is_in_place(user):
                continue
            self._req("PUT", f"/users/{username}", json={**user, **self._folder(f"ingest/{username}")})
            changed.append(username)
        return changed

    def ensure_service_account(self) -> None:
        """Create or realign the account the API and the worker reach the ingest area with (HTTP only).

        Raises when the name belongs to an account this app did not make for that purpose.
        """
        name = self.cfg.sftpgo_service_user
        account = {
            "username": name,
            "password": self.cfg.sftpgo_service_password,
            "status": 1,
            "description": "erclair: access of the API and the worker to the ingest area",
            "additional_info": SERVICE_MARK,
            "permissions": {"/": SERVICE_PERMISSIONS},
            # Never from the port cameras use
            "filters": {"denied_protocols": ["SSH", "FTP", "DAV"]},
            **self._folder(""),
        }
        current = self.get_user(name)
        if current is None:
            self._req("POST", "/users", json=account)
            return
        if current.get("additional_info") != SERVICE_MARK:
            raise SFTPGoError(409, f"account {name} exists and is not the service account")
        self._req("PUT", f"/users/{name}", json={**current, **account})

    # -- users ---------------------------------------------------------------
    def create_user(self, username: str, password: str, app_user_id: str) -> dict:
        return self._req(
            "POST",
            "/users",
            json={
                "username": username,
                "password": password,
                "status": 1,
                "description": "Managed by erclair",
                "additional_info": f"erclair:user:{app_user_id}",
                "permissions": {"/": PERMISSIONS},
                **self._folder(f"ingest/{username}"),
                "filters": {
                    # Cameras only speak FTP(S): close every other door.
                    "denied_protocols": ["SSH", "HTTP", "DAV"],
                },
            },
        )

    def get_user(self, username: str) -> dict | None:
        try:
            return self._req("GET", f"/users/{username}")
        except SFTPGoError as e:
            if e.status == 404:
                return None
            raise

    def list_users(self) -> dict[str, dict]:
        users: dict[str, dict] = {}
        offset = 0
        while True:
            page = self._req("GET", "/users", params={"offset": offset, "limit": 500}) or []
            users.update({u["username"]: u for u in page})
            if len(page) < 500:
                return users
            offset += 500

    def _update(self, username: str, **changes) -> None:
        user = self.get_user(username)
        if user is None:
            raise SFTPGoError(404, f"user {username} not found")
        user.update(changes)
        self._req("PUT", f"/users/{username}", json=user)

    def set_password(self, username: str, password: str) -> None:
        self._update(username, password=password)

    def set_enabled(self, username: str, enabled: bool) -> None:
        self._update(username, status=1 if enabled else 0)

    def delete_user(self, username: str) -> None:
        try:
            self._req("DELETE", f"/users/{username}")
        except SFTPGoError as e:
            if e.status != 404:
                raise

    # -- server ----------------------------------------------------------------
    def ftp_protocol(self) -> str | None:
        """The protocol cameras must use (`ftp`, `ftps`, `ftps_implicit`), from SFTPGo's own configuration.

        Read from the FTP binding listening on `API_FTP_PUBLIC_PORT`, else the first one (the public port may be
        mapped to another). None when the FTP service is off or SFTPGo cannot say: the card then shows no protocol
        rather than a guess. Kept for a minute; a failure is not kept.
        """
        cached = self._protocol
        if cached and time.monotonic() - cached[0] < STATUS_TTL:
            return cached[1]
        try:
            ftp = (self._req("GET", "/status") or {}).get("ftp") or {}
        except SFTPGoError, requests.RequestException:
            return None
        bindings = (ftp.get("bindings") or []) if ftp.get("is_active") else []
        binding = next((b for b in bindings if b.get("port") == self.cfg.ftp_public_port), None)
        binding = binding or (bindings[0] if bindings else None)
        protocol = PROTOCOLS.get(binding.get("tls_mode", 0)) if binding else None
        self._protocol = (time.monotonic(), protocol)
        return protocol

    def health(self) -> bool:
        try:
            return self._http.get(f"{self.cfg.sftpgo_url}/healthz", timeout=3).ok
        except requests.RequestException:
            return False
