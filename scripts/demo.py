"""The demo dataset of the screenshots: photographers, albums, a shared album and an import log.

Seeds an empty stack once, the way a real camera does: demo photographers are created through the
API, sample photos go over FTP with fake-camera.sh, and the worker stores them. Does nothing when the
dataset is already there: scripts/screenshots.sh keeps it between runs, and starts a new one when this
file, the samples, the fake camera or the worker change (or with `make screenshots RESEED=1`).

Env: API_ADMIN_LOGIN, API_ADMIN_PASSWORD, SHOTS_WEB_URL (default http://localhost:3001),
SHOTS_FTP_HOST / SHOTS_FTP_PORT (default 127.0.0.1:2121).
"""

import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = os.environ.get("SHOTS_WEB_URL", "http://localhost:3001").rstrip("/")
FTP_HOST = os.environ.get("SHOTS_FTP_HOST", "127.0.0.1")
FTP_PORT = os.environ.get("SHOTS_FTP_PORT", "2121")

# name, email, ftp username, photos sent by the camera, suspended
PHOTOGRAPHERS = [
    ("Inès Moreau", "ines@atelier-moreau.fr", "imoreau", 19, False),
    ("Hugo Martin", "hugo@hm-photo.fr", "hmartin", 5, False),
    ("Camille Roux", "camille@roux.photo", "croux", 0, False),
    ("Sacha Bernard", "sacha@bernard-images.fr", "sbernard", 0, True),
]
FEATURED = "imoreau"  # whose space is captured
SAMPLES = ROOT / "scripts" / "samples"
# Each album has its own folder of sample photos (scripts/samples/<folder>, credits in CREDITS.md), sent in file
# name order: the last one is the album's cover, every fourth one leaves the camera as a RAW file.
# The live album is what the space (and the README hero) shows. Its 11 photos fill the wall (web/src/lib/wall.ts) and
# are numbered for its tiles: the last is the big one, 01 comes right after it (`mishaps` sends it second to last),
# then 10 (the tall tile) down to 02. Wide pictures go where the tiles are wide.
LIVE_ALBUM = ("Escapade en Asie", "asia")
# Albums filled before the live one, so the albums page and the camera roll are not empty:
# (name, folder, shared). The camera roll gets the first photos, before any album.
# The shared one is the guest page, the share drawer and the albums list's highlight.
SHARED_ALBUM = "24h Vélos"
EARLIER_ALBUMS = [(SHARED_ALBUM, "velo", True)]
ROLL = "roll"  # the camera roll's photos
# Profile photos: scripts/samples/avatars/<ftp username>.jpg (a photographer without one keeps the initials)
AVATARS = SAMPLES / "avatars"


class Client:
    """Tiny JSON client keeping the session cookie (goes through the Next.js /api rewrite)."""

    def __init__(self) -> None:
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))

    def call(self, method: str, path: str, body: dict | None = None) -> dict:
        req = urllib.request.Request(
            f"{WEB}/api{path}",
            method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        with self.opener.open(req) as res:
            raw = res.read()
        return json.loads(raw) if raw else {}

    def login(self, login: str, password: str) -> Client:
        self.call("POST", "/auth/login", {"login": login, "password": password})
        return self


def seed() -> dict[str, tuple[str, str]] | None:
    """Create the demo accounts; returns {ftp_username: (login, web_password)}, or None when already seeded."""
    admin = Client().login(os.environ["API_ADMIN_LOGIN"], os.environ["API_ADMIN_PASSWORD"])
    existing = {u["ftp_username"] for u in admin.call("GET", "/admin/users")["users"]}
    demo = {p[2] for p in PHOTOGRAPHERS}
    if demo <= existing:
        return None
    if existing & demo:
        sys.exit(
            "The demo data is incomplete (an earlier seed stopped halfway): run `make screenshots RESEED=1`."
        )

    web_logins = {}
    for name, email, ftp_user, count, suspended in PHOTOGRAPHERS:
        created = admin.call(
            "POST",
            "/admin/users",
            {"name": name, "login": ftp_user, "email": email},
        )
        user_id, creds = created["user"]["id"], created["credentials"]
        web_logins[ftp_user] = (ftp_user, creds["web_password"])
        set_avatar(ftp_user, creds["web_password"])
        if ftp_user == FEATURED:
            me = Client().login(ftp_user, creds["web_password"])
            me.call("PUT", "/me/import", {"preset": "high"})
            me.call(
                "PUT",
                "/me/profile",
                {
                    "name": name,
                    "bio": "Photographe de voyage et de sport, entre Lyon et la Drôme. Reportage sincère, lumière naturelle.",
                    "links": [
                        {"kind": "phone", "value": "+33 6 12 34 56 78"},
                        {"kind": "email", "value": "contact@atelier-moreau.fr"},
                        {"kind": "website", "value": "atelier-moreau.fr"},
                        {"kind": "instagram", "value": "@atelier.moreau"},
                    ],
                },
            )
            # Camera roll first, then each album live in turn, the trip last (it stays live), the race shared.
            roll = photos(ROLL)
            camera(ftp_user, creds["ftp_password"], files=roll)
            stored = len(roll)
            settle(me, stored)  # the worker files a photo into the album that is live when it arrives
            for album_name, folder, shared in EARLIER_ALBUMS:
                album = me.call("POST", "/me/albums", {"name": album_name, "live": True})
                if shared:
                    me.call("PUT", f"/me/albums/{album['id']}/share", {})
                shots = photos(folder)
                camera(ftp_user, creds["ftp_password"], files=shots)
                stored += len(shots)
                settle(me, stored)
            live_name, live_folder = LIVE_ALBUM
            me.call("POST", "/me/albums", {"name": live_name, "live": True})
            # The import log shows every outcome: a few shots, a resend and a HEIF file, then the last shot.
            # Every photo of the live album is sent exactly once, so the wall shows no duplicate: one is
            # sent twice by `mishaps` (stored once), the others go before and after it.
            live_photos = photos(live_folder)
            if stored + len(live_photos) != count:
                sys.exit(
                    f"{ftp_user} should have {count} photos, the samples make {stored + len(live_photos)}."
                )
            camera(ftp_user, creds["ftp_password"], files=live_photos[1:-1])
            mishaps(ftp_user, creds["ftp_password"], live_photos[0])
            camera(ftp_user, creds["ftp_password"], files=live_photos[-1:])
        elif count:
            camera(ftp_user, creds["ftp_password"], count)
        if suspended:
            admin.call("PATCH", f"/admin/users/{user_id}", {"disabled": True})
    return web_logins


def set_avatar(login: str, web_password: str) -> None:
    """Give the demo photographer their profile photo, when scripts/samples/avatars has one."""
    path = AVATARS / f"{login}.jpg"
    if path.exists():
        Client().login(login, web_password).call(
            "PUT", "/me/avatar", {"image": base64.b64encode(path.read_bytes()).decode()}
        )


def photos(folder: str) -> list[Path]:
    return sorted((SAMPLES / folder).glob("*.jpg"))


def camera(ftp_user: str, ftp_password: str, count: int = 0, files: list[Path] | None = None) -> None:
    """Send `count` of the default samples from the camera, or exactly `files`, each once and in order."""
    with tempfile.TemporaryDirectory() as tmp:
        env = None
        if files:
            for f in files:
                shutil.copy(f, tmp)
            env, count = {**os.environ, "SAMPLES_DIR": tmp, "SAMPLES_IN_ORDER": "1"}, len(files)
        subprocess.run(
            [ROOT / "scripts" / "fake-camera.sh", ftp_user, ftp_password, str(count), FTP_HOST, FTP_PORT],
            check=True,
            stdout=subprocess.DEVNULL,
            env=env,
        )


def mishaps(ftp_user: str, ftp_password: str, sample: Path) -> None:
    """One more photo sent twice (a duplicate) and a HEIF file (rejected), as a camera sometimes does."""
    files = [("DSC09120.JPG", sample), ("DSC09120-1.JPG", sample)]
    with tempfile.TemporaryDirectory() as tmp:
        heif = Path(tmp) / "IMG_0042.HEIC"
        heif.write_bytes(b"\x00\x00\x00\x18ftypheic" + os.urandom(4096))
        files.append(("IMG_0042.HEIC", heif))
        for name, path in files:
            url = f"ftp://{ftp_user}:{ftp_password}@{FTP_HOST}:{FTP_PORT}/DCIM/100MSDCF/{name}"
            subprocess.run(["curl", "-sS", "--ftp-create-dirs", "-T", str(path), url], check=True)
            time.sleep(1)


def settle(me: Client, expected: int, timeout: float = 120) -> None:
    """Wait until the worker has stored `expected` photos and nothing is left to process."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        space = me.call("GET", "/me/space")
        if space["photos"]["count"] >= expected and not space["pending"]:
            return
        time.sleep(1)
    sys.exit("Timed out waiting for the worker to process the demo photos.")


def wait_for_worker(login: str, password: str, expected: int, timeout: float = 120) -> None:
    me = Client().login(login, password)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        space = me.call("GET", "/me/space")
        if space["photos"]["count"] >= expected and not space["pending"]:
            return
        time.sleep(2)
    sys.exit("Timed out waiting for the worker to process the demo photos.")


def main() -> None:
    logins = seed()
    if logins is None:
        print("Demo data already seeded.")
        return
    print("Waiting for the worker…")
    featured = next(p for p in PHOTOGRAPHERS if p[2] == FEATURED)
    wait_for_worker(*logins[FEATURED], expected=featured[3])
    wait_for_worker(*logins["hmartin"], expected=5)


if __name__ == "__main__":
    main()
