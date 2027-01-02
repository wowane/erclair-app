"""Sign-in, sign-out, account menu and password reset in a real browser.

Selectors use ids, roles and structure rather than French copy, so wording changes do not break them.
"""

import re
import uuid

import pytest
from playwright.sync_api import Page, expect
from stack import message_to
from ui import MOBILE, horizontal_overflow, sign_in


def test_wrong_password_shows_an_error(page: Page):
    page.goto("/login")
    page.locator("#login").fill("nobody")
    page.locator("#password").fill("wrong-password")
    page.locator("button[type=submit]").click()
    expect(page.get_by_role("alert")).to_be_visible()
    expect(page).to_have_url(re.compile(r"/login$"))


def test_signed_out_visitors_are_sent_to_login(page: Page):
    page.goto("/space")
    expect(page).to_have_url(re.compile(r"/login$"))


def test_photographers_cannot_open_the_admin(page: Page, photographer):
    sign_in(page, photographer.credentials)
    page.goto("/admin")
    expect(page).to_have_url(re.compile(r"/space$"))


@pytest.mark.parametrize("phone", [False, True], ids=["desktop", "phone"])
def test_account_menu_groups_the_account_and_sign_out(browser, base_url, photographer, phone):
    context = browser.new_context(base_url=base_url, **(MOBILE if phone else {}))
    try:
        page = context.new_page()
        sign_in(page, photographer.credentials)
        trigger, menu = page.locator("#account-trigger"), page.locator("#account-menu")
        expect(menu).to_have_count(0)
        trigger.click()
        expect(trigger).to_have_attribute("aria-expanded", "true")
        expect(menu.locator('a[href="/account"]')).to_be_visible()
        page.keyboard.press("Escape")
        expect(menu).to_have_count(0)
        expect(trigger).to_be_focused()

        trigger.click()
        menu.locator('a[href="/account"]').click()
        expect(page).to_have_url(re.compile(r"/account$"))
        expect(menu).to_have_count(0)

        trigger.click()
        page.locator("#sign-out").click()
        expect(page).to_have_url(re.compile(r"/login$"))
        page.goto("/space")
        expect(page).to_have_url(re.compile(r"/login$"))
    finally:
        context.close()


def test_forgotten_password_pages(page: Page):
    # A link that was never issued is the same dead end as an expired one, and offers a way out.
    page.goto("/reset-password/not-a-real-token")
    expect(page.locator("#reset-invalid")).to_be_visible()
    page.locator("#reset-invalid a").click()
    expect(page).to_have_url(re.compile(r"/forgot-password$"))
    # With e-mail set up the form answers the same whoever types what; without it the page says so.
    if page.locator("#identifier").count():
        page.locator("#identifier").fill("nobody-e2e")
        page.locator("button[type=submit]").click()
        expect(page.locator("#forgot-sent")).to_be_visible()
    else:
        expect(page.locator("#forgot-unavailable")).to_be_visible()
    page.goto("/login")
    assert page.locator("#forgot-link").count() == page.evaluate(
        "fetch('/api/public/instance').then(r => r.json()).then(j => Number(j.password_reset))"
    )


def test_a_new_address_is_confirmed_from_its_own_mailbox(browser, base_url, page: Page, photographer):
    """Asked for on the computer, confirmed on a phone that is not signed in."""
    email = f"e2e-moved-{uuid.uuid4().hex[:8]}@erclair.test"
    before = photographer.api.json_call("GET", "/auth/me")["user"]["email"]
    sign_in(page, photographer.credentials)
    page.goto("/account")
    form = page.locator("form", has=page.locator("#email"))
    form.locator("#email").fill(email)
    form.locator("button[type=submit]").click()
    expect(page.locator("#email-saved")).to_have_attribute("data-pending", "true")
    path = re.search(r"/confirm-email/[\w-]+", message_to(email)).group(0)

    context = browser.new_context(base_url=base_url, **MOBILE)
    try:
        phone = context.new_page()
        phone.goto(path)
        expect(phone.locator("#change-confirm")).to_be_visible()
        assert horizontal_overflow(phone) <= 0
        # Opening the link is not enough.
        assert photographer.api.json_call("GET", "/auth/me")["user"]["email"] == before
        phone.locator("#change-confirm").click()
        expect(phone.locator("#change-done")).to_be_visible()
        assert photographer.api.json_call("GET", "/auth/me")["user"]["email"] == email
        phone.goto(path)
        expect(phone.locator("#change-invalid")).to_be_visible()
    finally:
        context.close()
