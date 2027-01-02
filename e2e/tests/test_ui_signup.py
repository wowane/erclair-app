"""Open sign-up in a real browser, from the admin's switch to the new photographer's space, e-mail included."""

import re
import uuid

import pytest
from playwright.sync_api import Page, expect
from stack import message_to
from ui import MOBILE, horizontal_overflow, sign_in


@pytest.mark.serial  # opens the instance to everyone
@pytest.mark.parametrize("phone", [False, True], ids=["desktop", "phone"])
def test_a_stranger_signs_up_once_the_admin_allows_it(
    browser, base_url, page: Page, admin, admin_credentials, cleanup, phone
):
    tag = uuid.uuid4().hex[:8]
    email = f"e2e-signup-{tag}@erclair.test"
    context = browser.new_context(base_url=base_url, **(MOBILE if phone else {}))
    try:
        guest = context.new_page()
        guest.goto("/login")
        expect(guest.locator("#login")).to_be_visible()
        expect(guest.locator("#signup-link")).to_have_count(0)  # closed by default
        guest.goto("/signup")
        expect(guest.locator("#signup-closed")).to_be_visible()

        sign_in(page, admin_credentials)
        page.goto("/admin/settings/general")
        page.locator('#general-signup [data-value="true"]').click()
        expect(page.locator("#signup-open")).to_be_visible()

        guest.goto("/login")
        guest.locator("#signup-link").click()
        expect(guest).to_have_url(re.compile(r"/signup$"))
        guest.locator("#email").fill("not-an-address")
        guest.locator("button[type=submit]").click()
        expect(guest.locator("#email")).to_have_attribute("aria-invalid", "true")
        assert horizontal_overflow(guest) <= 0
        guest.locator("#email").fill(email)
        guest.locator("button[type=submit]").click()
        expect(guest.locator("#signup-sent")).to_be_visible()

        token = re.search(r"/signup/([\w-]+)", message_to(email)).group(1)
        guest.goto(f"/signup/{token}")
        guest.locator("#name").fill(f"Sacha Libre {tag}")
        guest.locator("#login").fill("support")  # reserved: refused without using the link up
        guest.locator("#password").fill("a-long-enough-password")
        guest.locator("button[type=submit]").click()
        expect(guest.locator("#login")).to_have_attribute("aria-invalid", "true")
        guest.locator("#login").fill(f"e2e-sig-{tag}")
        assert horizontal_overflow(guest) <= 0
        guest.locator("button[type=submit]").click()
        expect(guest.locator("#join-done")).to_be_visible()
        guest.locator("#join-open").click()
        expect(guest).to_have_url(re.compile(r"/space$"))

        # The link worked once; the way out asks for another one.
        guest.goto(f"/signup/{token}")
        expect(guest.locator("#signup-invalid")).to_be_visible()
        guest.locator("#signup-invalid a").click()
        expect(guest).to_have_url(re.compile(r"/signup$"))
    finally:
        admin.json_call("PUT", "/admin/settings", {"signup_enabled": None})
        context.close()
        for user in admin.json_call("GET", "/admin/users")["users"]:
            if user["email"] == email:
                cleanup(user["id"])


@pytest.mark.serial
def test_an_address_taken_since_the_link_was_sent_is_explained(page: Page, admin, cleanup):
    """The error is about the address, which the form does not hold: it must show all the same."""
    tag = uuid.uuid4().hex[:8]
    email = f"e2e-signup-{tag}@erclair.test"
    admin.json_call("PUT", "/admin/settings", {"signup_enabled": "true"})
    try:
        page.goto("/signup")
        page.locator("#email").fill(email)
        page.locator("button[type=submit]").click()
        expect(page.locator("#signup-sent")).to_be_visible()
        page.goto(re.search(r"/signup/[\w-]+", message_to(email)).group(0))
        created = admin.json_call(
            "POST", "/admin/users", {"name": "Sacha", "login": f"e2e-{tag}", "email": email}, expect=201
        )
        cleanup(created["user"]["id"])
        page.locator("#name").fill(f"Sacha Libre {tag}")
        page.locator("#login").fill(f"e2e-sig-{tag}")
        page.locator("#password").fill("a-long-enough-password")
        page.locator("button[type=submit]").click()
        expect(page.locator("#join-error")).to_be_visible()
        expect(page.locator("#join-done")).to_have_count(0)
    finally:
        admin.json_call("PUT", "/admin/settings", {"signup_enabled": None})
