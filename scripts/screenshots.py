"""Capture the README screenshots (docs/screenshots/*.png) from the demo dataset (scripts/demo.py).

scripts/screenshots.sh starts the demo stack, seeds it once and runs this in the `screenshots`
container: Chrome driven by Playwright, the same pixels on every machine.

Env: API_ADMIN_LOGIN, API_ADMIN_PASSWORD, SHOTS_WEB_URL (default http://localhost:3001).
"""

import os
import re
import sys
from urllib.parse import urlparse

from demo import FEATURED, ROOT, SHARED_ALBUM, WEB, Client
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

OUT = ROOT / "docs" / "screenshots"
RAW_NAME = re.compile(r"\.(ARW|NEF|CR2|DNG)$")  # fake RAW files with a preview and exposure settings

# Linux headless Chrome hints glyph advances to whole pixels: letters drift apart and word spaces collapse.
CHROME_ARGS = ["--font-render-hinting=none"]

DESKTOP = {"viewport": {"width": 1440, "height": 900}, "device_scale_factor": 1}
MOBILE = {
    "viewport": {"width": 390, "height": 844},
    "device_scale_factor": 2,
    "is_mobile": True,
    "has_touch": True,
}


# Images hidden by the layout (the wall on a phone, the pulse on desktop) are lazy and never load.
VISIBLE_IMAGES_LOADED = (
    "[...document.images].filter(i => i.getClientRects().length).every(i => i.complete && i.naturalWidth > 0)"
)


def shoot(
    browser,
    name: str,
    path: str,
    context: dict,
    login: tuple[str, str] | None,
    full_page=False,
    action=None,
):
    ctx = browser.new_context(**context, locale="fr-FR", color_scheme="light")
    page = ctx.new_page()
    if login:
        page.goto(f"{WEB}/login")
        page.fill("input[name=login]", login[0])
        page.fill("input[type=password]", login[1])
        page.click("button[type=submit]")
        # The form goes to `/`, which the server sends on to the landing page: wait for that one, or its
        # navigation could land after the `goto` below.
        page.wait_for_url(lambda url: urlparse(url).path not in ("/", "/login"))
    page.goto(f"{WEB}{path}")
    page.wait_for_load_state("networkidle")
    # Every thumbnail decoded, fonts ready: no half-loaded frames.
    page.wait_for_function(f"document.fonts.status === 'loaded' && {VISIBLE_IMAGES_LOADED}")
    if action:
        try:
            action(page)
        except PlaywrightTimeout:
            # Say what the browser was showing: a bare selector timeout tells nothing.
            body = page.inner_text("body")[:300].replace("\n", " | ")
            sys.exit(f"{name}: the page at {page.url} did not offer what the shot needs. It shows: {body}")
        page.wait_for_function(VISIBLE_IMAGES_LOADED)
    page.wait_for_timeout(1200)  # image fade-ins
    page.screenshot(path=str(OUT / f"{name}.png"), full_page=full_page)
    ctx.close()
    print(f"  docs/screenshots/{name}.png")


def sign_in_password(login: str, admin: tuple[str, str]) -> str:
    """A fresh web password for a demo photographer: the one shown at creation is gone on a kept stack."""
    client = Client().login(*admin)
    user = next(u for u in client.call("GET", "/admin/users")["users"] if u["login"] == login)
    return client.call("POST", f"/admin/users/{user['id']}/web-password")["web_password"]


def compose_duo(browser, name: str, desktop: str, phone: str) -> None:
    """One picture of the same screen on desktop and on a phone, the phone on the right overlapping it."""
    import base64

    def data(shot: str) -> str:
        return "data:image/png;base64," + base64.b64encode((OUT / f"{shot}.png").read_bytes()).decode()

    ctx = browser.new_context(viewport={"width": 1560, "height": 900}, device_scale_factor=2)
    page = ctx.new_page()
    page.set_content(f"""<!doctype html><html><body style="margin:0;background:transparent">
<div id="duo" style="position:relative;width:1560px;height:900px">
  <img src="{data(desktop)}" style="position:absolute;left:24px;top:74px;width:1200px;border-radius:16px;
    box-shadow:0 30px 60px -30px rgb(24 36 26 / .45),0 0 0 1px rgb(24 36 26 / .08)">
  <div style="position:absolute;right:24px;top:24px;width:372px;padding:10px;border-radius:52px;background:#18241a;
    box-shadow:0 40px 70px -30px rgb(24 36 26 / .6)">
    <img src="{data(phone)}" style="display:block;width:372px;border-radius:42px">
  </div>
</div></body></html>""")
    page.wait_for_function("[...document.images].every((i) => i.complete && i.naturalWidth)")
    page.locator("#duo").screenshot(path=str(OUT / f"{name}.png"), omit_background=True)
    ctx.close()
    print(f"  docs/screenshots/{name}.png")


def main() -> None:
    admin = (os.environ["API_ADMIN_LOGIN"], os.environ["API_ADMIN_PASSWORD"])
    logins = {FEATURED: (FEATURED, sign_in_password(FEATURED, admin))}
    OUT.mkdir(parents=True, exist_ok=True)
    print("Capturing…")
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(channel="chrome", args=CHROME_ARGS)
        except Exception:
            browser = pw.chromium.launch(args=CHROME_ARGS)
        me = Client().login(*logins[FEATURED])
        wedding = next(a for a in me.call("GET", "/me/albums")["albums"] if a["name"] == SHARED_ALBUM)
        slug = me.call("GET", f"/me/albums/{wedding['id']}")["album"]["share"]["slug"]

        def open_viewer(selector: str):
            def run(page):
                page.click(selector)
                page.wait_for_selector("dialog.viewer .viewer-slide.is-current img.viewer-img")

            return run

        def to_raw(page):
            """Browse to a RAW photo: the demo JPEGs carry no EXIF, the fake RAW files do."""
            name = page.locator("dialog.viewer .viewer-name")
            for _ in range(40):
                current = name.inner_text()
                if RAW_NAME.search(current):
                    break
                page.keyboard.press("ArrowRight")
                try:
                    page.wait_for_function(
                        "n => document.querySelector('dialog.viewer .viewer-name').textContent !== n",
                        arg=current,
                        timeout=3000,
                    )
                except PlaywrightTimeout:
                    break  # last photo: keep it
            page.wait_for_selector("dialog.viewer .viewer-slide.is-current img.viewer-img")

        def viewer_raw(page):
            open_viewer(".photos-wall .ph-open")(page)
            to_raw(page)

        def viewer_info(page):
            open_viewer(".live-last")(page)
            to_raw(page)
            page.click("dialog.viewer .viewer-btn[aria-pressed]")

        def open_share(page):
            page.click("#share-album")
            page.wait_for_selector("dialog.share-modal[open] #share-panel")

        def open_guest_card(page):
            page.click("#guest-byline")
            page.wait_for_selector("dialog#guest-card[open] .pcard-links")

        shoot(browser, "login", "/login", DESKTOP, None)
        shoot(browser, "login-mobile", "/login", MOBILE, None)
        shoot(browser, "admin", "/admin/settings/photographers", DESKTOP, admin)
        # Desktop: the live wall with its dock and settings drawer, then the screens around it.
        shoot(browser, "space", "/space", DESKTOP, logins[FEATURED])
        shoot(
            browser,
            "viewer",
            "/space",
            DESKTOP,
            logins[FEATURED],
            action=viewer_raw,
        )
        shoot(browser, "albums", "/albums", DESKTOP, logins[FEATURED])
        shoot(browser, "share", f"/albums/{wedding['id']}", DESKTOP, logins[FEATURED], action=open_share)
        shoot(browser, "journal", "/space/imports", DESKTOP, logins[FEATURED])
        shoot(browser, "guest", f"/a/{slug}", DESKTOP, None)
        shoot(browser, "account", "/account", DESKTOP, logins[FEATURED])
        # Phone: the pulse, albums, the camera tab and the photo sheet.
        shoot(browser, "space-mobile", "/space", MOBILE, logins[FEATURED])
        shoot(browser, "viewer-mobile", "/space", MOBILE, logins[FEATURED], action=viewer_info)
        shoot(browser, "albums-mobile", "/albums", MOBILE, logins[FEATURED])
        shoot(
            browser, "share-mobile", f"/albums/{wedding['id']}", MOBILE, logins[FEATURED], action=open_share
        )
        shoot(browser, "camera-mobile", "/space/camera", MOBILE, logins[FEATURED])
        shoot(browser, "guest-mobile", f"/a/{slug}", MOBILE, None)
        shoot(browser, "guest-card-mobile", f"/a/{slug}", MOBILE, None, action=open_guest_card)
        # The README hero: the space on desktop with the phone beside it.
        compose_duo(browser, "space-duo", "space", "space-mobile")
        browser.close()


if __name__ == "__main__":
    main()
