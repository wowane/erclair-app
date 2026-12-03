"""Two-factor sign-in in a real browser: the second step, its methods and the account page."""

import base64
import hashlib
import hmac
import re
import struct
import time

from playwright.sync_api import Page, expect
from stack import Photographer

PERIOD = 30


def totp_code(secret: str, step_offset: int = 0) -> str:
    """The code an authenticator app shows (RFC 6238), `step_offset` periods from now."""
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    digest = hmac.new(key, struct.pack(">Q", int(time.time() // PERIOD) + step_offset), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    return f"{(struct.unpack('>I', digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 10**6:06d}"


def enrol_totp(who: Photographer) -> tuple[str, list[str]]:
    """Turn the authenticator app on through the API; returns its secret and the recovery codes."""
    secret = who.api.json_call("POST", "/me/mfa/totp", {"password": who.web_password})["secret"]
    done = who.api.json_call("POST", "/me/mfa/totp/confirm", {"code": totp_code(secret)})
    return secret, done["recovery_codes"]


def password_step(page: Page, who: Photographer) -> None:
    page.goto("/login")
    page.locator("#login").fill(who.login)
    page.locator("#password").fill(who.web_password)
    page.locator("button[type=submit]").click()
    expect(page.locator("#mfa-step")).to_be_visible()


def test_the_second_step_signs_in_with_an_authenticator_code(page: Page, photographer: Photographer):
    secret, _ = enrol_totp(photographer)
    password_step(page, photographer)
    expect(page).to_have_url(re.compile(r"/login$"))  # not signed in yet

    page.locator("#mfa-code").fill("000000")
    page.locator("#mfa-step button[type=submit]").click()
    expect(page.get_by_role("alert")).to_be_visible()
    expect(page).to_have_url(re.compile(r"/login$"))

    page.locator("#mfa-code").fill(totp_code(secret, 1))  # the code enrolment used is spent: the next one
    page.locator("#mfa-step button[type=submit]").click()
    page.wait_for_url(re.compile(r"/space$"))


def test_a_recovery_code_signs_in_once(page: Page, browser, base_url, photographer: Photographer):
    _, recovery = enrol_totp(photographer)
    password_step(page, photographer)
    page.locator("#mfa-recovery-link").click()
    page.locator("#mfa-code").fill(recovery[0])
    page.locator("#mfa-step button[type=submit]").click()
    page.wait_for_url(re.compile(r"/space$"))

    other = browser.new_context(base_url=base_url).new_page()
    try:
        password_step(other, photographer)
        other.locator("#mfa-recovery-link").click()
        other.locator("#mfa-code").fill(recovery[0])
        other.locator("#mfa-step button[type=submit]").click()
        expect(other.get_by_role("alert")).to_be_visible()
        expect(other).to_have_url(re.compile(r"/login$"))
    finally:
        other.context.close()


def test_going_back_returns_to_the_password(page: Page, photographer: Photographer):
    enrol_totp(photographer)
    password_step(page, photographer)
    page.locator("#mfa-back").click()
    expect(page.locator("#password")).to_be_visible()


def test_the_account_page_shows_and_sets_up_the_factors(page: Page, photographer: Photographer):
    page.goto("/login")
    page.locator("#login").fill(photographer.login)
    page.locator("#password").fill(photographer.web_password)
    page.locator("button[type=submit]").click()
    page.wait_for_url(re.compile(r"/space$"))
    page.goto("/account")
    expect(page.locator("#security")).to_be_visible()
    expect(page.locator("#mfa-switch [data-value=off]")).to_have_attribute("aria-checked", "true")
    expect(page.locator("#mfa-panel")).to_have_count(
        0
    )  # the methods stay hidden until the switch is turned on
    page.locator("#mfa-switch [data-value=on]").click()
    expect(page.locator("#mfa-panel")).to_be_visible()

    page.locator("#mfa-totp-start").click()  # the password is asked in a dialog
    page.locator("#mfa-password").fill(photographer.web_password)
    page.locator("#mfa-password-confirm").click()
    expect(page.locator("#mfa-totp .share-qr svg")).to_be_visible()  # the QR code of the setup
    expect(page.locator("#mfa-totp-confirm")).to_be_disabled()  # until a code is typed
    page.locator("#mfa-totp-code").fill("000000")
    page.locator("#mfa-totp-confirm").click()
    expect(page.get_by_role("alert")).to_be_visible()  # a wrong code locks nobody out
    expect(page.locator("#mfa-switch [data-value=on]")).to_have_attribute(
        "aria-checked", "true"
    )  # still being set up
    page.reload()
    expect(page.locator("#mfa-panel")).to_have_count(0)  # nothing was turned on
