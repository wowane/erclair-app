"""Shared albums as the photographer and as a guest.

Selectors use ids, roles and structure rather than French copy, so wording changes do not break them.
"""

import re
import uuid

from playwright.sync_api import Page, expect
from stack import unique_jpeg, wait_for
from ui import MOBILE, drag_down, horizontal_overflow, phone_context, sign_in


def unique_name(name: str) -> str:
    """Share addresses derive from the album name and are unique across the instance: with a shared name,
    a test could be handed the address another one just stopped sharing."""
    return f"{name} {uuid.uuid4().hex[:6]}"


def test_shared_album_with_password_on_a_guest_phone(page: Page, browser, base_url, photographer):
    """The photographer shares an album behind a password; a guest scans, unlocks and browses it."""
    album = photographer.api.json_call(
        "POST", "/me/albums", {"name": unique_name("Mariage Claire"), "live": True}, expect=201
    )
    photographer.camera.upload({"DSC00101.JPG": unique_jpeg(1), "DSC00102.JPG": unique_jpeg(2)})
    photographer.wait_for_photos(2, album["id"])

    sign_in(page, photographer.credentials)
    page.goto(f"/albums/{album['id']}")
    page.locator("#share-album").click()
    page.locator("#share-enable input[type=checkbox]").check()
    page.locator("#share-password").fill("claire2026")
    page.locator("#share-enable button[type=submit]").click()
    panel = page.locator("#share-panel")
    expect(panel.locator("svg.qr path")).to_have_count(1)
    slug = panel.locator("#share-url strong").inner_text()
    assert slug.startswith("mariage-claire")

    guest = browser.new_context(base_url=base_url, **MOBILE)
    try:
        phone = guest.new_page()
        phone.goto(f"/a/{slug.upper()}")  # typed by hand, capitals and all
        expect(phone).to_have_url(re.compile(rf"/a/{slug}$"))
        # Every page a guest sees links to the erclair website.
        expect(phone.locator("footer #site-link")).to_have_attribute("href", "https://erclair.io")
        phone.locator("#album-password").fill("wrong")
        phone.locator("#unlock button[type=submit]").click()
        expect(phone.get_by_role("alert")).to_be_visible()
        phone.locator("#album-password").fill("claire2026")
        phone.locator("#unlock button[type=submit]").click()

        tiles = phone.locator(".jgrid li button")
        expect(tiles).to_have_count(2)
        overflow = horizontal_overflow(phone)
        assert overflow <= 0, f"shared album scrolls horizontally by {overflow}px at 390px"
        tiles.first.click()
        viewer = phone.locator("dialog.viewer")
        expect(viewer.locator(".viewer-slide.is-current img.viewer-img")).to_be_visible()
        download = viewer.locator("a.viewer-btn").get_attribute("href")
        assert download.endswith("/file?download=1")  # a JPEG's original; a RAW would get its web size
        phone.keyboard.press("Escape")

        # Stopping the share breaks the link, even for a guest who already unlocked it.
        page.locator("#share-panel .share-foot > button").click()
        page.locator("dialog[open] .actions .btn-danger-solid").click()
        expect(page.locator("#share-panel")).to_have_count(0)
        assert phone.goto(f"/a/{slug}").status == 404
    finally:
        guest.close()


def test_guests_meet_the_photographer_from_a_shared_album(page: Page, browser, base_url, photographer):
    """The photographer fills in their profile; a guest opens their card from the album and finds how to reach them."""
    sign_in(page, photographer.credentials)
    page.goto("/account")
    page.locator("#profile-name").fill("Inès Moreau")
    page.locator("#profile-bio").fill("Weddings and portraits.")
    rows = page.locator("#profile-form .link-row")
    for kind, value in [
        ("phone", "+33 6 12 34 56 78"),
        ("website", "atelier-moreau.fr"),
        ("instagram", "@Atelier.Moreau"),
    ]:
        page.locator("#profile-link-add").click()
        row = rows.last
        row.locator(".link-logo").click()
        row.locator(f".link-option[data-kind={kind}]").click()
        row.locator("input").fill(value)
    page.locator("#profile-form button[type=submit]").click()
    expect(page.locator("#profile-form .alert-ok")).to_be_visible()
    expect(rows.nth(1).locator("input")).to_have_value("https://atelier-moreau.fr")  # what the API kept
    rows.nth(2).locator(".link-grip").focus()
    page.keyboard.press("ArrowUp")  # the handle reorders from the keyboard: instagram moves above the website
    expect(rows.nth(1).locator("input")).to_have_value(re.compile("^@atelier.moreau$", re.I))
    rows.nth(2).locator(".link-grip").focus()
    page.keyboard.press("ArrowUp")  # and back
    expect(rows.nth(1).locator("input")).to_have_value("https://atelier-moreau.fr")
    rows.nth(0).locator("input").fill("call me")
    page.locator("#profile-form button[type=submit]").click()
    expect(page.locator("#profile-form .error")).to_have_count(1)
    rows.nth(0).locator(".link-remove").click()  # a link can be removed
    page.locator("#profile-form button[type=submit]").click()
    expect(page.locator("#profile-form .alert-ok")).to_be_visible()
    expect(rows).to_have_count(2)
    expect(page.locator("input[name=login]")).to_have_count(0)  # the login cannot be edited

    album = photographer.api.json_call(
        "POST", "/me/albums", {"name": unique_name("Mariage Claire")}, expect=201
    )
    share = photographer.api.json_call("PUT", f"/me/albums/{album['id']}/share", {})
    context = browser.new_context(base_url=base_url, **MOBILE)
    try:
        phone = context.new_page()
        phone.goto(f"/a/{share['slug']}")
        # Guests never manage sharing: no share button in the hero.
        expect(
            phone.locator(".guest-hero-inner > :is(a, button:not(#guest-byline), .guest-actions)")
        ).to_have_count(0)
        phone.locator("#guest-byline").click()
        card = phone.locator("#guest-card")
        expect(card).to_be_visible()
        expect(card.locator('a[href^="mailto:"]')).to_have_count(0)  # the account address is never offered
        expect(card).not_to_contain_text("@erclair.test")
        expect(card.locator('a[href="https://www.instagram.com/atelier.moreau"]')).to_be_visible()
        expect(card.locator('a[href="https://atelier-moreau.fr"]')).to_have_attribute(
            "rel", "noopener noreferrer"
        )
        phone.keyboard.press("Escape")  # eases out, then closes
        expect(card).not_to_be_visible()
        # On a phone the card is a sheet: a short pull springs back, a long one puts it away.
        phone.locator("#guest-byline").click()
        expect(card).to_be_visible()
        card.evaluate("el => Promise.all(el.getAnimations().map(a => a.finished))")
        drag_down(phone, "#guest-card", 30)
        expect(card).to_be_visible()
        drag_down(phone, "#guest-card", 250)
        expect(card).not_to_be_visible()
        phone.locator("#guest-byline").click()  # opens again, back in place
        expect(card).to_be_in_viewport(ratio=1)
        card.evaluate("el => Promise.all(el.getAnimations().map(a => a.finished))")
        drag_down(phone, "#guest-card", 50, flick=True)  # short but fast
        expect(card).not_to_be_visible()
        # A card taller than the screen opens at its top, scrolls, and only closes when pulled from there.
        phone.set_viewport_size({"width": 390, "height": 360})
        phone.locator("#guest-byline").click()
        expect(card).to_be_visible()
        card.evaluate("el => Promise.all(el.getAnimations().map(a => a.finished))")
        assert card.evaluate("el => el.scrollHeight > el.clientHeight && el.scrollTop === 0")
        drag_down(phone, "#guest-card", -150)
        wait_for(lambda: card.evaluate("el => el.scrollTop > 0"), "the card to scroll", timeout=5, every=0.1)
        card.evaluate("el => el.scrollTo(0, el.scrollHeight)")
        drag_down(phone, "#guest-card", 100)
        expect(card).to_be_visible()
        card.evaluate("el => el.scrollTo(0, 0)")
        drag_down(phone, "#guest-card", 200)
        expect(card).not_to_be_visible()
        phone.set_viewport_size(MOBILE["viewport"])
        overflow = horizontal_overflow(phone)
        assert overflow <= 0
    finally:
        context.close()


def test_guest_phone_saves_a_shared_photo_to_the_gallery(browser, base_url, photographer):
    """A guest saves the shared original (never a RAW) from the shared album, without signing in."""
    album = photographer.api.json_call(
        "POST", "/me/albums", {"name": unique_name("Fête"), "live": True}, expect=201
    )
    photographer.camera.upload({"DSC00801.JPG": unique_jpeg(801)})
    photographer.wait_for_photos(1, album["id"])
    slug = photographer.api.json_call("PUT", f"/me/albums/{album['id']}/share", {}, expect=200)["slug"]
    context = phone_context(browser, base_url, share_sheet=True)
    try:
        page = context.new_page()
        page.goto(f"/a/{slug}")
        page.locator(".jgrid li button").first.click()
        viewer = page.locator("dialog.viewer")
        viewer.locator("#viewer-save").click()
        page.wait_for_function("window.__shared.length === 1")
        (file,) = page.evaluate("window.__shared")[0]
        assert file["type"] == "image/jpeg" and file["size"] > 0
        # The shot details are part of what guests get.
        viewer.locator("button[aria-pressed]").click()
        expect(viewer.locator(".viewer-sheet .shot-list")).to_be_visible()
    finally:
        context.close()
