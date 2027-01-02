"""Layout checks at 390 px: no horizontal scroll, footer, back buttons.

Selectors use ids, roles and structure rather than French copy, so wording changes do not break them.
"""

import re

import pytest
from playwright.sync_api import expect
from ui import MOBILE, horizontal_overflow, phone_context, sign_in


@pytest.mark.parametrize(
    "path, who",
    [
        ("/login", None),
        ("/signup", None),
        ("/confirm-email/unknown", None),
        ("/space", "photographer"),
        ("/space/camera", "photographer"),
        ("/albums", "photographer"),
        ("/account", "photographer"),
        ("/space/imports", "photographer"),
        ("/admin/settings/photographers", "admin"),
        ("/admin/settings/state", "admin"),
        ("/admin/settings/analytics", "admin"),
        ("/admin/settings/general", "admin"),
        ("/admin/settings/email", "admin"),
        ("/admin/settings/customize", "admin"),
    ],
)
def test_no_horizontal_scroll_at_390px(browser, base_url, path, who, photographer, admin_credentials):
    context = browser.new_context(base_url=base_url, **MOBILE)
    try:
        page = context.new_page()
        if who == "photographer":
            sign_in(page, photographer.credentials)
        elif who == "admin":
            sign_in(page, admin_credentials)
        page.goto(path)
        page.wait_for_load_state("networkidle")
        overflow = horizontal_overflow(page)
        assert overflow <= 0, f"{path} scrolls horizontally by {overflow}px at 390px"
    finally:
        context.close()


# Scrolled to the end, which floating bars cover the footer (the logo linking to the source)?
COVERED_FOOTER = """() => {
  window.scrollTo({ top: document.documentElement.scrollHeight, behavior: "instant" });
  const parts = [...document.querySelectorAll("footer.site-foot > *")].map((el) => el.getBoundingClientRect());
  const bars = [...document.querySelectorAll(".tabbar, .fab, .dock")].filter((el) => el.checkVisibility());
  const hit = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
  return bars.filter((bar) => parts.some((p) => hit(p, bar.getBoundingClientRect()))).map((bar) => bar.className);
}"""


@pytest.mark.parametrize(
    "path, who, phone",
    [
        ("/login", None, True),
        ("/login", None, False),
        ("/space", "photographer", True),  # tab bar
        ("/space", "photographer", False),  # live dock
        ("/albums", "photographer", True),  # tab bar and "+"
        ("/albums", "photographer", False),  # "+"
        ("/admin/settings/photographers", "admin", True),  # "+" without a tab bar
    ],
)
def test_every_page_ends_on_the_site_link(
    browser, base_url, path, who, phone, photographer, admin_credentials
):
    """Every page links to the erclair website, never hidden under the dock, the tab bar or the "+"."""
    context = browser.new_context(base_url=base_url, **(MOBILE if phone else {}))
    try:
        page = context.new_page()
        if who == "photographer":
            sign_in(page, photographer.credentials)
        elif who == "admin":
            sign_in(page, admin_credentials)
        page.goto(path)
        page.wait_for_load_state("networkidle")
        link = page.locator("footer #site-link")
        expect(link).to_have_attribute("href", "https://erclair.io")
        assert page.evaluate(COVERED_FOOTER) == [], f"the footer of {path} is covered"
        expect(link).to_be_in_viewport()
        # The API version is for signed-in users only.
        expect(page.locator("footer #api-version")).to_have_count(1 if who else 0)
    finally:
        context.close()


def test_back_buttons_sit_on_the_title_line_and_lead_home_on_a_phone(browser, base_url, photographer):
    """A round 40 px button left of the title, vertically centred on it, never above it; it goes back."""
    album = photographer.api.json_call("POST", "/me/albums", {"name": "Séance Léa"}, expect=201)
    pages = [
        ("/space/camera", r"/space$"),
        (f"/albums/{album['id']}", r"/albums$"),
        ("/albums/roll", r"/albums$"),
    ]
    context = phone_context(browser, base_url)
    try:
        page = context.new_page()
        sign_in(page, photographer.credentials)
        for path, parent in pages:
            page.goto(path)
            back, title = page.locator("a.back-round"), page.locator("main h1").first
            expect(back).to_be_visible()
            b, t = back.bounding_box(), title.bounding_box()
            assert (round(b["width"]), round(b["height"])) == (40, 40), f"{path}: back button is {b}"
            assert b["x"] + b["width"] <= t["x"], f"{path}: back button is not left of the title"
            centres = abs((b["y"] + b["height"] / 2) - (t["y"] + t["height"] / 2))
            assert centres <= 8, f"{path}: back button and title are {centres:.0f}px apart vertically"
            assert back.get_attribute("aria-label"), f"{path}: the icon-only button needs an accessible name"
            overflow = horizontal_overflow(page)
            assert overflow <= 0, f"{path} scrolls horizontally by {overflow}px"
            back.click()
            expect(page).to_have_url(re.compile(parent))
    finally:
        context.close()
