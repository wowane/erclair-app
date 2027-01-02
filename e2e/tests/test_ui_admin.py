"""The administration space: system page, settings, invitations.

Selectors use ids, roles and structure rather than French copy, so wording changes do not break them.
"""

import re

import pytest
from playwright.sync_api import Page, expect
from stack import wait_for
from ui import sign_in


def test_admin_status_section_reports_every_service(page: Page, admin_credentials):
    sign_in(page, admin_credentials)
    page.goto("/admin/system")  # old address of the system view
    expect(page).to_have_url(re.compile(r"/admin/settings/state$"))
    expect(page.locator('#service-web [data-name="WEB_LOCALE"]')).to_be_visible()  # first tab open by default
    page.locator("#tab-api").click()
    expect(page.locator('#service-api [data-name="API_S3_LIBRARY_BUCKET"]')).to_be_visible()
    worker = page.locator('[id^="tab-worker-"][data-online="true"]').first
    worker.click()
    expect(page.locator('[id^="service-worker-"] [data-name="exiftool"]')).to_be_visible()


@pytest.mark.serial  # the camera time zone applies to every photographer's imports
def test_admin_changes_the_camera_time_zone_on_the_fly(page: Page, admin_credentials):
    sign_in(page, admin_credentials)
    page.goto("/admin/settings/general")
    expect(page.locator("#general-locale")).to_be_visible()
    zone = page.locator("#general-timezone")
    expect(zone).to_be_visible()
    if zone.is_disabled():
        pytest.skip("API_CAMERA_TIMEZONE is set in the environment: the setting is locked")
    original = zone.input_value()
    chosen = "Asia/Tokyo" if original != "Asia/Tokyo" else "Europe/Paris"
    try:
        zone.select_option(chosen)
        expect(page.get_by_role("status")).to_be_visible()
        page.reload()
        expect(zone).to_have_value(chosen)  # saved, no restart
    finally:
        zone.select_option(original)
        expect(zone).to_have_value(original)


def test_admin_lands_on_administration(page: Page, admin_credentials):
    sign_in(page, admin_credentials)
    expect(page).to_have_url(re.compile(r"/admin/settings/state$"))
    expect(page.locator('.topbar nav a[href="/admin/settings"]')).to_have_attribute("aria-current", "page")
    page.goto("/admin")  # the photographer list is a section of Administration
    expect(page).to_have_url(re.compile(r"/admin/settings/photographers$"))
    expect(page.locator('.topbar nav a[href="/admin/settings"]')).to_have_attribute("aria-current", "page")


def test_admin_invites_a_photographer_who_signs_up(
    browser, base_url, page: Page, admin, admin_credentials, cleanup
):
    sign_in(page, admin_credentials)
    tag = re.sub(r"\W", "", page.evaluate("crypto.randomUUID()"))[:8]
    email = f"e2e-invite-{tag}@erclair.test"

    page.goto("/admin/settings/photographers")
    page.locator("#tab-invitations").click()
    page.locator("#invite-photographer").click()
    page.locator("#invite-email").fill(email)
    page.locator("#invite-dialog button[type=submit]").click()
    # The link is shown once, whether the e-mail went out or not.
    link = page.locator("#invite-dialog .cfield .v").inner_text()
    assert "/invite/" in link
    page.locator("#invite-dialog .actions .btn:not(.btn-ghost)").click()  # Done
    expect(page.locator(f'#invitation-list li[data-email="{email}"]')).to_have_attribute(
        "data-status", "pending"
    )

    # The invited person opens the link on their own browser and picks their credentials.
    context = browser.new_context(base_url=base_url)
    try:
        guest = context.new_page()
        guest.goto("/invite/" + link.rsplit("/invite/", 1)[1])
        guest.locator("#name").fill(f"Nina Neuve {tag}")
        guest.locator("#login").fill(f"e2e-inv-{tag}")
        guest.locator("#password").fill("a-long-enough-password")
        guest.locator("button[type=submit]").click()
        expect(guest.locator("#join-done")).to_be_visible()
        assert re.fullmatch(r"[a-z2-9]{16}", guest.locator("#join-done .cfield .v").nth(1).inner_text())
        guest.locator("#join-open").click()
        expect(guest).to_have_url(re.compile(r"/space$"))

        # The link worked once.
        again = context.new_page()
        again.goto("/invite/" + link.rsplit("/invite/", 1)[1])
        expect(again.locator("#invite-invalid")).to_be_visible()
    finally:
        context.close()
        users = admin.json_call("GET", "/admin/users")["users"]
        for user in users:
            if user["email"] == email:
                cleanup(user["id"])

    page.reload()
    page.locator("#tab-invitations").click()
    expect(page.locator(f'#invitation-list li[data-email="{email}"]')).to_have_attribute(
        "data-status", "accepted"
    )


def test_admin_email_and_general_pages_offer_their_settings(page: Page, admin_credentials):
    sign_in(page, admin_credentials)
    page.goto("/admin/settings/email")
    expect(page.locator("#mail-provider")).to_be_visible()
    page.goto("/admin/settings/general")
    expect(page.locator("#general-public-url")).to_be_visible()


@pytest.mark.serial  # the tracking script runs for every visitor of the instance
def test_admin_tracking_script_runs_except_on_credential_pages(page: Page, admin, admin_credentials):
    sign_in(page, admin_credentials)
    page.goto("/admin/settings/analytics")
    try:
        page.locator("#analytics-script").fill("<script>window.e2eTracked = true</script>")
        with page.expect_response("**/api/admin/settings") as saved:
            page.locator("form:has(#analytics-script) button[type=submit]").click()
        assert saved.value.ok
        page.goto("/login")
        page.wait_for_function("window.e2eTracked === true")
        for path in (
            "/invite/unknown",
            "/signup/unknown",
            "/confirm-email/unknown",
            "/reset-password/unknown",
            "/admin/settings/analytics",
        ):
            page.goto(path)
            page.wait_for_load_state("networkidle")
            assert page.evaluate("window.e2eTracked") is None, path
    finally:
        admin.json_call("PUT", "/admin/settings", {"analytics_script": None})


def test_admin_edits_the_messages_inside_the_email_section(page: Page, admin_credentials):
    sign_in(page, admin_credentials)
    page.goto("/admin/settings/email")
    expect(page.locator("#mail-provider")).to_be_visible()  # sending and messages share the page
    expect(page.locator("#mail-banner")).to_be_visible()
    expect(page.locator("#mail-template-html")).to_be_enabled()
    expect(page.locator("#mail-template-html-reset")).to_be_visible()  # no tab nor switch hides a setting


# A logo as an admin may have it: an SVG, turned into a PNG by the browser.
SVG_LOGO = (
    b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 40">'
    b'<rect width="120" height="40" rx="8" fill="#ffffff"/></svg>'
)


@pytest.mark.serial  # the identity changes every page of the instance
def test_admin_rebrands_the_instance(browser, base_url, page: Page, admin, admin_credentials):
    sign_in(page, admin_credentials)
    page.goto("/admin/settings/customize")
    try:
        page.locator("#brand-name").fill("Studio E2E")
        page.locator("#brand-tagline").fill("Every shot, right away.")
        page.locator('#brand-theme label[data-theme="lagoon"]').click()
        page.locator("#footer-text-input").fill("Studio E2E, Lyon")
        page.locator("#footer-add-link").click()
        page.locator(".link-edit input").nth(0).fill("Legal")
        page.locator(".link-edit input").nth(1).fill("https://example.test/legal")
        page.locator('#footer-signature [data-value="false"]').click()
        # Previewed first: the app itself has not changed yet.
        expect(page.locator("#brand-preview .bp")).to_have_attribute("data-theme", "lagoon")
        expect(page.locator("html")).to_have_attribute("data-theme", "sage")
        page.locator("#branding-savebar button[type=submit]").click()
        expect(page.locator("#branding-savebar")).to_have_count(0)
        expect(page.locator("html")).to_have_attribute("data-theme", "lagoon")

        page.locator("#asset-logo-file").set_input_files(
            {"name": "logo.svg", "mimeType": "image/svg+xml", "buffer": SVG_LOGO}
        )
        expect(page.locator(".topbar-brand img")).to_have_attribute("src", re.compile(r"/assets/logo\?v="))

        context = browser.new_context(base_url=base_url)
        try:
            visitor = context.new_page()
            visitor.goto("/login")
            expect(visitor).to_have_title(re.compile(r"Studio E2E$"))
            expect(visitor.locator("html")).to_have_attribute("data-theme", "lagoon")
            expect(visitor.locator(".auth-brand .tagline")).to_have_text("Every shot, right away.")
            logo = visitor.locator(".auth-brand img")
            expect(logo).to_be_visible()
            assert logo.evaluate("img => img.complete && img.naturalWidth > 0")
            expect(visitor.locator("#footer-text")).to_have_text("Studio E2E, Lyon")
            expect(visitor.locator("#footer-links a")).to_have_attribute("href", "https://example.test/legal")
            expect(visitor.locator("#site-link")).to_have_count(0)
        finally:
            context.close()
    finally:
        keys = ("brand_name", "brand_tagline", "theme", "footer_text", "footer_links", "footer_signature")
        admin.json_call("PUT", "/admin/settings", dict.fromkeys(keys))
        admin.json_call("DELETE", "/admin/branding/logo", {})


@pytest.mark.serial  # the colours apply to every page of the instance
def test_admin_picks_colours_of_their_own(page: Page, admin, admin_credentials):
    sign_in(page, admin_credentials)
    page.goto("/admin/settings/customize")
    try:
        page.locator('#brand-theme label[data-theme="custom"]').click()
        page.locator("#color-brand-code").fill("#123456")
        # Too close to the main colour: kept as typed, and the colour used instead is announced.
        page.locator("#color-accent-code").fill("#223a52")
        expect(page.locator("#custom-colors .color-adjusted")).to_be_visible()
        page.locator("#branding-savebar button[type=submit]").click()
        expect(page.locator("#branding-savebar")).to_have_count(0)
        html = page.locator("html")
        expect(html).to_have_attribute("data-theme", "custom")
        assert html.evaluate("e => getComputedStyle(e).getPropertyValue('--brand').trim()") == "#123456"
        expect(page.locator(".topbar")).to_be_visible()
        page.reload()
        expect(page.locator("#color-brand-code")).to_have_value("#123456")  # saved
    finally:
        admin.json_call("PUT", "/admin/settings", {"theme": None, "theme_colors": None})


def test_unsaved_customization_asks_before_leaving(page: Page, admin_credentials):
    sign_in(page, admin_credentials)
    page.goto("/admin/settings/customize")
    page.locator("#brand-name").fill("Draft only")
    page.locator("#settings-email").click()
    dialog = page.locator("#leave-dialog")
    expect(dialog).to_be_visible()
    dialog.locator(".btn-ghost").click()  # stay: the draft is still there
    expect(dialog).to_be_hidden()
    expect(page).to_have_url(re.compile(r"/admin/settings/customize$"))
    expect(page.locator("#brand-name")).to_have_value("Draft only")
    page.locator("#settings-email").click()
    page.locator("#leave-confirm").click()
    expect(page).to_have_url(re.compile(r"/admin/settings/email$"))


def test_an_unreadable_picture_is_named_and_not_sent(page: Page, admin_credentials):
    sign_in(page, admin_credentials)
    page.goto("/admin/settings/customize")
    sent = []
    page.on("request", lambda r: sent.append(r.url) if "/api/admin/branding/" in r.url else None)

    def refused() -> bool:  # a page still hydrating ignores the file: give it again
        page.locator("#asset-logo-file").set_input_files(
            {"name": "logo.png", "mimeType": "image/png", "buffer": b"not a picture"}
        )
        return page.locator('#asset-logo .error[data-field="file"]').is_visible()

    wait_for(refused, "the picture to be refused", timeout=10, every=0.2)
    assert sent == []
