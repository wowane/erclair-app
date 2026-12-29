"""The ingest area, reached through SFTPGo's HTTP API: the worker never touches the disk that holds it.

The worker signs in as a *service account* (made by the API) whose home is the parent of every camera's folder:

  /ingest/<login>/…                          written by the camera over FTP, one chroot per photographer
  /processing/<login>/<epoch>~<ftp path>     claimed by the worker, being ingested
  /quarantine/<reason>/<login>/…             refused files

A file is *claimed* (moved to `processing/`) before it is read: a camera sending the same name again then writes a new
file, which the worker's deletion cannot hit. The claim's name keeps the upload time and the camera's path, so a claim
left by a crash is resumed as it was, in one folder per photographer.

SFTPGo runs with atomic uploads (`SFTPGO_COMMON__UPLOAD_MODE=1`): a file gets its name once its transfer is over. Until
then it sits in the same folder as `.sftpgo-upload.<id>.<name>` (since SFTPGo 2.8): never taken, however long the camera
stalls. One left behind by a crash of SFTPGo is handed over after `ABANDONED_AFTER`, for quarantine.
"""

import logging
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from urllib.parse import unquote

import requests

from .observability import metrics

log = logging.getLogger("erclair_worker")

INGEST = "/ingest"
PROCESSING = "/processing"
QUARANTINE = "/quarantine"

PARTIAL_PREFIX = ".sftpgo-upload."  # SFTPGo's name for a file being sent; the API skips it too
ABANDONED_AFTER = timedelta(hours=24)  # without a byte written: far beyond SFTPGo's idle timeout

DIRECTORY = 1 << 31  # the directory bit of a listing's `mode` (Go's fs.ModeDir)
TOKEN_TTL = 15 * 60  # SFTPGo's tokens last 20 minutes
NAME_LIMIT = 240  # bytes of a claim's name: file systems stop at 255
CHUNK = 1024 * 1024


class IngestError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(f"SFTPGo {status}: {message}")
        self.status = status


@dataclass(frozen=True)
class IngestFile:
    """A file a camera sent: whose it is, what the import log records, and where it sits now."""

    ftp_username: str
    ftp_path: str  # as the camera sees it: "/DCIM/100MSDCF/DSC1.JPG"
    location: str  # path in the service account's tree
    size: int
    uploaded_at: datetime

    @property
    def filename(self) -> str:
        return self.ftp_path.rsplit("/", 1)[-1]

    @property
    def partial(self) -> bool:
        """Not (or never) sent in full: SFTPGo has not given it its name."""
        return self.filename.startswith(PARTIAL_PREFIX)

    def as_named_by_camera(self) -> IngestFile:
        """The same file under the name the camera gave it, for the import log (`location` does not change)."""
        if not self.partial:
            return self
        folder = self.ftp_path.removesuffix(self.filename)
        name = self.filename.removeprefix(PARTIAL_PREFIX).partition(".")[2]
        return replace(self, ftp_path=folder + (name or self.filename))


def claim_name(file: IngestFile) -> str:
    """`<epoch seconds>~<ftp path, its slashes escaped>`: one flat folder per photographer."""
    prefix = f"{int(file.uploaded_at.timestamp())}~"
    escaped = file.ftp_path.lstrip("/").replace("%", "%25").replace("/", "%2F")
    if len((prefix + escaped).encode()) > NAME_LIMIT:  # a very deep path: keep the end of the file name
        escaped = file.filename.replace("%", "%25")
        while len((prefix + escaped).encode()) > NAME_LIMIT:
            escaped = escaped[1:]
    return prefix + escaped


def parse_claim_name(name: str) -> tuple[datetime, str] | None:
    """(upload time, ftp path) of a claim, or None for a name the worker did not write."""
    stamp, separator, escaped = name.partition("~")
    if not separator or not stamp.isdigit() or not escaped:
        return None
    return datetime.fromtimestamp(int(stamp), UTC), "/" + unquote(escaped)


class IngestArea:
    def __init__(self, url: str, user: str, password: str):
        self.url = url.rstrip("/")
        self.auth = (user, password)
        self.http = requests.Session()
        self._token: str | None = None
        self._token_at = 0.0

    # -- plumbing ------------------------------------------------------------
    def _bearer(self) -> str:
        if self._token is None or time.monotonic() - self._token_at > TOKEN_TTL:
            r = self.http.get(f"{self.url}/api/v2/user/token", auth=self.auth, timeout=10)
            if r.status_code != 200:
                raise IngestError(r.status_code, "the service account cannot sign in")
            self._token = r.json()["access_token"]
            self._token_at = time.monotonic()
        return self._token

    def _request(self, method: str, endpoint: str, allow: tuple[int, ...] = (), **kw) -> requests.Response:
        """One call to the user API. A refused token is renewed once; statuses in `allow` are the caller's."""
        for attempt in (1, 2):
            r = self.http.request(
                method,
                f"{self.url}/api/v2/user/{endpoint}",
                headers={"Authorization": f"Bearer {self._bearer()}"},
                timeout=60,
                **kw,
            )
            if r.status_code != 401 or attempt == 2:
                break
            self._token = None  # SFTPGo restarted, or the account changed
        if r.status_code >= 400 and r.status_code not in allow:
            raise IngestError(r.status_code, r.text.strip()[:200])
        return r

    def _list(self, directory: str) -> list[dict]:
        r = self._request("GET", "dirs", allow=(404,), params={"path": directory})
        return [] if r.status_code == 404 else r.json() or []

    def _make_dirs(self, directory: str) -> None:
        # SFTPGo answers 500 when the folder is already there; a real failure shows on the move that follows.
        self._request("POST", "dirs", allow=(500,), params={"path": directory, "mkdir_parents": "true"})

    def _move(self, source: str, target: str) -> bool:
        """False when the source is not there (any more). The target's folder is made when missing."""
        params = {"path": source, "target": target}
        r = self._request("POST", "file-actions/move", allow=(404,), params=params)
        if r.status_code == 404:  # also what a missing target folder answers
            self._make_dirs(target.rsplit("/", 1)[0])
            r = self._request("POST", "file-actions/move", allow=(404,), params=params)
        return r.status_code != 404

    # -- the area ------------------------------------------------------------
    def _accounts(self, area: str) -> list[str]:
        return [entry["name"] for entry in self._list(area) if entry["mode"] & DIRECTORY]

    def _of_each_account(
        self, area: str, files: Callable[[str], Iterable[IngestFile]]
    ) -> Iterator[IngestFile]:
        """The files of every account's folder. One that cannot be listed is logged and left for a later pass: it
        never holds the other photographers back."""
        for username in self._accounts(area):
            try:
                found = list(files(username))
            except IngestError, requests.RequestException:
                metrics.ERRORS.labels("list").inc()
                log.exception("could not list %s/%s, will retry", area, username)
                continue
            yield from found

    def uploads(self) -> Iterator[IngestFile]:
        """Every file cameras have finished sending, account by account, and the partial ones they gave up on."""
        abandoned = datetime.now(UTC) - ABANDONED_AFTER
        return self._of_each_account(
            INGEST,
            lambda username: (
                f for f in self._walk(username, "") if not f.partial or f.uploaded_at < abandoned
            ),
        )

    def _walk(self, username: str, folder: str) -> Iterator[IngestFile]:
        for entry in self._list(f"{INGEST}/{username}{folder}"):
            path = f"{folder}/{entry['name']}"
            if entry["mode"] & DIRECTORY:
                yield from self._walk(username, path)
            else:
                yield IngestFile(
                    username,
                    path,
                    f"{INGEST}/{username}{path}",
                    entry.get("size", 0),  # omitted when 0
                    datetime.fromisoformat(entry["last_modified"]),
                )

    def claimed(self) -> list[IngestFile]:
        """Files claimed earlier and still there: a crash or a failure left them to be resumed."""
        return list(self._of_each_account(PROCESSING, self._claims))

    def _claims(self, username: str) -> Iterator[IngestFile]:
        for entry in self._list(f"{PROCESSING}/{username}"):
            parsed = parse_claim_name(entry["name"])
            location = f"{PROCESSING}/{username}/{entry['name']}"
            if parsed is None or entry["mode"] & DIRECTORY:
                log.warning("ignoring %s: not a claim", location)
                continue
            uploaded_at, ftp_path = parsed
            yield IngestFile(username, ftp_path, location, entry.get("size", 0), uploaded_at)

    def claim(self, file: IngestFile) -> IngestFile | None:
        """Move an upload to `processing/`. None when it is gone: the camera is overwriting it, or removed it."""
        target = f"{PROCESSING}/{file.ftp_username}/{claim_name(file)}"
        return replace(file, location=target) if self._move(file.location, target) else None

    def read(self, file: IngestFile) -> Iterator[bytes]:
        with self._request("GET", "files", params={"path": file.location}, stream=True) as r:
            yield from r.iter_content(CHUNK)  # a body shorter than its Content-Length raises

    def delete(self, file: IngestFile) -> None:
        self._request("DELETE", "files", allow=(404,), params={"path": file.location})

    def quarantine(self, file: IngestFile, reason: str) -> None:
        target = f"{QUARANTINE}/{reason}/{file.ftp_username}{file.ftp_path}"
        if not self._move(file.location, target):
            raise IngestError(404, f"{file.location} could not be moved to quarantine")
