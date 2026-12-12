"""Albums as .zip: the photographer downloads every JPEG and every RAW, a guest downloads theirs (never a RAW).

Camera to zip through the real stack: the API records the request, the worker builds the archive into S3, the browser
follows the signed URL. Selectors use ids and structure, never copy.
"""

import io
import uuid
import zipfile

from playwright.sync_api import Page, expect
from stack import fake_raw, unique_jpeg
from ui import MOBILE, horizontal_overflow, sign_in

ARCHIVE_TIMEOUT = 60_000  # ms: the worker polls every few seconds, then streams the files


def zip_names(page: Page, href: str) -> list[str]:
    """Download the archive the way the browser does (signed redirect to S3) and list it."""
    r = page.request.get(href)
    assert r.ok, f"{href}: {r.status}"
    assert "attachment" in r.headers.get("content-disposition", "")
    return sorted(zipfile.ZipFile(io.BytesIO(r.body())).namelist())


def album_with_jpeg_and_raw(photographer, live: bool = True) -> dict:
    """A JPEG and a RAW, received live; or received in the camera roll and moved into the album (no live to wait
    the end of)."""
    album = photographer.api.json_call(
        "POST", "/me/albums", {"name": f"Mariage {uuid.uuid4().hex[:6]}", "live": live}, expect=201
    )
    photographer.camera.upload({"DSC00201.JPG": unique_jpeg(1), "DSC00202.ARW": fake_raw()})
    if live:
        photographer.wait_for_photos(2, album["id"])
    else:
        ids = [p["id"] for p in photographer.wait_for_photos(2)]
        photographer.api.json_call("POST", f"/me/albums/{album['id']}/photos/add", {"ids": ids})
    return album


def test_the_photographer_downloads_every_jpeg_and_every_raw(page: Page, photographer):
    album = album_with_jpeg_and_raw(photographer)
    sign_in(page, photographer.credentials)
    page.goto(f"/albums/{album['id']}")
    page.locator("#album-download").click()
    sheet = page.locator("dialog.archive-modal[open]")
    for kind, expected in (("jpeg", ["DSC00201.JPG"]), ("raw", ["DSC00202.ARW"])):
        row = sheet.locator(f"#archive-{kind}")
        expect(row).to_have_attribute("data-state", "none")
        row.locator(".archive-action").click()  # "prepare now", even while live
        expect(row).to_have_attribute("data-state", "ready", timeout=ARCHIVE_TIMEOUT)
        href = row.locator("a.archive-action").get_attribute("href")
        assert href == f"/api/me/albums/{album['id']}/archives/{kind}/download"
        assert zip_names(page, href) == expected


def test_the_camera_roll_offers_no_zip(page: Page, photographer):
    photographer.camera.upload({"DSC00301.JPG": unique_jpeg(2)})
    photographer.wait_for_photos(1)
    sign_in(page, photographer.credentials)
    page.goto("/albums/roll")
    expect(page.locator("#select-photos")).to_be_visible()
    expect(page.locator("#album-download")).to_have_count(0)


def test_stopping_the_live_prepares_the_archives(photographer):
    album = album_with_jpeg_and_raw(photographer)
    photographer.api.json_call("PUT", "/me/live-album", {"album_id": None})
    found = photographer.api.json_call("GET", f"/me/albums/{album['id']}/archives")["archives"]
    assert {a["kind"]: a["state"] for a in found} == {"jpeg": "preparing", "raw": "preparing"}


def test_a_guest_phone_downloads_the_album_without_raw(browser, base_url, photographer):
    album = album_with_jpeg_and_raw(photographer, live=False)
    slug = photographer.api.json_call("PUT", f"/me/albums/{album['id']}/share", {})["slug"]

    guest = browser.new_context(base_url=base_url, **MOBILE)
    try:
        phone = guest.new_page()
        phone.goto(f"/a/{slug}")
        phone.locator("#guest-download").click()
        row = phone.locator("dialog.archive-modal[open] #archive-guest")
        expect(row).to_be_visible()
        overflow = horizontal_overflow(phone)
        assert overflow <= 0, f"download sheet scrolls horizontally by {overflow}px at 390px"
        expect(row).to_have_attribute("data-state", "none")
        row.locator(".archive-action").click()
        expect(row).to_have_attribute("data-state", "ready", timeout=ARCHIVE_TIMEOUT)
        href = row.locator("a.archive-action").get_attribute("href")
        assert href == f"/api/public/albums/{slug}/archive/download"
        # The JPEG as sent, the RAW as its web size: never the .ARW.
        assert zip_names(phone, href) == ["DSC00201.JPG", "DSC00202.jpg"]
    finally:
        guest.close()


def test_guests_wait_for_the_end_of_a_live_album(browser, base_url, photographer):
    album = photographer.api.json_call(
        "POST", "/me/albums", {"name": f"Soirée {uuid.uuid4().hex[:6]}", "live": True}, expect=201
    )
    photographer.camera.upload({"DSC00401.JPG": unique_jpeg(3)})
    photographer.wait_for_photos(1, album["id"])
    slug = photographer.api.json_call("PUT", f"/me/albums/{album['id']}/share", {})["slug"]

    guest = browser.new_context(base_url=base_url, **MOBILE)
    try:
        phone = guest.new_page()
        phone.goto(f"/a/{slug}")
        phone.locator("#guest-download").click()
        row = phone.locator("dialog.archive-modal[open] #archive-guest")
        expect(row).to_have_attribute("data-state", "none")
        expect(row.locator(".archive-action")).to_have_count(0)  # nothing to start while live
    finally:
        guest.close()
