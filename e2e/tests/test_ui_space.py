"""The photographer's space: live feed, camera setup, phone layout.

Selectors use ids, roles and structure rather than French copy, so wording changes do not break them.
"""

import re

from playwright.sync_api import Page, expect
from stack import Camera, Credentials, unique_jpeg
from ui import MOBILE, sign_in


def test_admin_onboards_a_photographer_whose_photos_show_up_live(
    page: Page, browser, base_url, admin_credentials, cleanup
):
    sign_in(page, admin_credentials)
    expect(page).to_have_url(re.compile(r"/admin/settings/state$"))

    page.goto("/admin/new")
    tag = re.sub(r"\W", "", page.evaluate("crypto.randomUUID()"))[:8]
    page.locator("#name").fill(f"Inès Moreau {tag}")
    page.locator("#login").fill(f"e2e-ui-{tag}")
    page.locator("button[type=submit]").click()

    # Credentials are shown once: login (also the FTP username), web password, FTP password.
    values = page.locator(".creds .cfield .v")
    expect(values).to_have_count(3)
    login, web_password, ftp_password = values.all_inner_texts()
    user_href = page.locator(".creds a[href^='/admin/users/']").get_attribute("href")
    cleanup(user_href.rsplit("/", 1)[-1])
    assert login == f"e2e-ui-{tag}" and re.fullmatch(r"[a-z2-9]{16}", ftp_password)

    # The photographer signs in on their own browser and keeps the space open while shooting.
    context = browser.new_context(base_url=base_url)
    try:
        space = context.new_page()
        sign_in(space, Credentials(login, web_password))
        expect(space).to_have_url(re.compile(r"/space$"))
        expect(space.locator(".feed .imp-row")).to_have_count(0)

        Camera(login, ftp_password).upload({"DSC00042.JPG": unique_jpeg()})
        # The import log shows each received file on its own line, under its import.
        photo = space.locator(".feed button.imp-row-in").first
        expect(photo).to_be_visible(timeout=60_000)  # the space refreshes on its own
        expect(space.locator(".feed .imp-name").first).to_have_text("DSC00042.JPG")
        expect(space.locator(".feed-imp")).to_have_count(1)

        # The live wall and the dock show the same photo, the camera counts as connected.
        expect(space.locator("#live-wall .ph")).to_have_count(1)
        expect(space.locator("#space-dock .dock-live")).to_have_class(re.compile(r"\bis-live\b"))
        expect(space.locator("#space-dock .dock-count strong")).to_have_text("1")

        photo.click()
        viewer = space.locator("dialog.viewer")
        expect(viewer).to_be_visible()
        expect(viewer.locator(".viewer-name")).to_have_text("DSC00042.JPG")
        space.keyboard.press("Escape")
        expect(viewer).to_be_hidden()

        # The details open from the viewer's (i) button, as a panel next to the photo on wide screens.
        space.locator("#live-wall .ph-open").first.click()
        space.locator("dialog.viewer button[aria-pressed]").click()
        expect(space.locator("dialog.viewer .viewer-info")).to_be_visible()
        space.keyboard.press("Escape")
    finally:
        context.close()


def test_ftp_card_help_opens_a_sheet_then_the_camera_setup_page(page: Page, photographer):
    sign_in(page, photographer.credentials)
    page.locator("#ftp-help").click()
    sheet = page.locator("dialog.help-modal")
    expect(sheet).to_be_visible()
    expect(sheet.locator("#help-tab-phone")).to_have_attribute("aria-selected", "true")
    expect(sheet.locator(".steps li").first).to_be_visible()  # the phone's hotspot steps come first
    sheet.locator("#help-tab-camera").click()
    expect(sheet.locator("#help-tab-camera")).to_have_attribute("aria-selected", "true")
    expect(sheet.locator(".steps li").first).to_be_visible()
    sheet.locator("a[href='/space/camera']").click()  # the full page, with the brand manuals
    expect(page).to_have_url(re.compile(r"/space/camera$"))
    expect(page.locator("#setup-steps li").first).to_be_visible()
    manuals = page.locator("#brand-manuals a[href^='https://']")
    expect(manuals).to_have_count(4)  # Sony, Canon, Nikon, Fujifilm
    expect(manuals.first).to_have_attribute("target", "_blank")
    # The photographer's FTP card sits next to the steps, without a help link to itself.
    expect(page.locator(".ftp-card .cfield").first).to_be_visible()
    expect(page.locator("#ftp-help")).to_have_count(0)
    page.locator("a.back-round").click()
    expect(page).to_have_url(re.compile(r"/space$"))


def test_phone_opens_on_the_pulse_and_reaches_the_camera_tab(browser, base_url, photographer):
    """On a phone the space keeps the desktop palette: pulse and latest photo, then a tab bar to the camera settings."""
    photographer.camera.upload({"DSC00301.JPG": unique_jpeg(301)})
    photographer.wait_for_photos(1)
    context = browser.new_context(base_url=base_url, **MOBILE)
    try:
        page = context.new_page()
        sign_in(page, photographer.credentials)
        expect(page.locator(".live-hero .pulse-core strong")).to_have_text("1")
        expect(page.locator(".live-hero .live-last")).to_be_visible()
        expect(page.locator("#live-wall")).to_be_hidden()  # the wall and dock are for wide screens
        expect(page.locator("#space-dock")).to_be_hidden()
        expect(page.locator(".space-drawer")).to_be_hidden()
        expect(page.locator(".tabbar a[aria-current=page]")).to_have_attribute("href", "/space")

        page.locator(".live-last").click()
        viewer = page.locator("dialog.viewer")
        expect(viewer).to_be_visible()
        page.locator("dialog.viewer .viewer-btn[aria-pressed]").click()  # details: a bottom sheet
        expect(viewer.locator(".viewer-info")).to_be_visible()
        page.keyboard.press("Escape")

        page.locator('.tabbar a[href="/space/camera"]').click()
        expect(page).to_have_url(re.compile(r"/space/camera$"))
        flow, drawer = page.locator("#import-flow"), page.locator(".space-drawer")
        expect(flow.locator(".stop")).to_have_count(3)
        expect(drawer.locator(".cfield").first).to_be_visible()
        # The route (is it sending, quality, album) comes before the one-time credentials.
        assert flow.bounding_box()["y"] < drawer.bounding_box()["y"]
    finally:
        context.close()
