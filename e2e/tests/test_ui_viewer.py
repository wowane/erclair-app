"""The photo viewer: shot details, gestures, preloading, saving originals.

Selectors use ids, roles and structure rather than French copy, so wording changes do not break them.
"""

import re

from playwright.sync_api import Page, expect
from stack import fake_raw, unique_jpeg, wait_for
from ui import (
    MOBILE,
    Finger,
    double_tap,
    horizontal_overflow,
    long_press,
    phone_context,
    pinch,
    sign_in,
    swipe,
)


def test_viewer_lists_the_shot_details(page: Page, photographer):
    photographer.camera.upload({"DSC00501.ARW": fake_raw("sony")})
    photographer.wait_for_photos(1)
    sign_in(page, photographer.credentials)
    page.locator("#live-wall .ph-open").first.click()
    page.locator("dialog.viewer button[aria-pressed]").click()
    details = page.locator("dialog.viewer .viewer-info")
    expect(details).to_be_visible()
    # Camera, lens, focal length, aperture, shutter speed, ISO, capture date, format.
    expect(details.locator(".shot-list > div")).to_have_count(8)
    expect(details.locator(".shot-list dd").nth(4)).to_have_text("1/250 s")


def test_phone_shows_the_shot_details_by_button_and_by_swipe(browser, base_url, photographer):
    """The (i) button and an upward swipe open the details sheet; a downward swipe closes it, then the viewer."""
    photographer.camera.upload({"DSC00601.ARW": fake_raw("sony")})
    photographer.wait_for_photos(1)
    context = phone_context(browser, base_url)
    try:
        page = context.new_page()
        sign_in(page, photographer.credentials)
        page.goto("/albums/roll")
        page.locator(".photos-gallery .ph-open").first.click()
        viewer = page.locator("dialog.viewer")
        sheet = viewer.locator(".viewer-sheet")
        expect(sheet).to_have_count(0)

        viewer.locator("button[aria-pressed]").click()
        expect(sheet.locator(".viewer-info")).to_be_visible()
        # Camera, lens, focal length, aperture, shutter speed, ISO, capture date, format.
        expect(sheet.locator(".shot-list > div")).to_have_count(8)
        expect(sheet.locator(".shot-list dd").nth(4)).to_have_text("1/250 s")
        view = MOBILE["viewport"]

        def fits() -> bool:  # the sheet slides up: wait for it to settle
            box = sheet.locator(".viewer-info").bounding_box()
            return (
                box["x"] >= 0
                and box["x"] + box["width"] <= view["width"]
                and box["y"] + box["height"] <= view["height"] + 1
            )

        wait_for(fits, "the details sheet to fit the screen", timeout=5, every=0.2)

        swipe(page, dy=300)  # pull the sheet down: only the sheet goes
        expect(sheet).to_have_count(0)
        expect(viewer).to_have_attribute("open", "")
        expect(viewer.locator("button[aria-pressed]")).to_have_attribute("aria-pressed", "false")

        swipe(page, dy=-300)  # up: the details come back
        expect(sheet.locator(".viewer-info")).to_be_visible()
        viewer.locator("button[aria-pressed]").click()
        expect(sheet).to_have_count(0)

        swipe(page, dy=400)  # down with nothing open: the viewer closes
        expect(viewer).to_have_count(0)
    finally:
        context.close()


def test_phone_saves_originals_to_the_gallery_through_the_share_sheet(browser, base_url, photographer):
    """One photo from the viewer, several through selection: the share sheet gets the real JPEG files."""
    photographer.camera.upload({f"DSC0070{i}.JPG": unique_jpeg(700 + i) for i in range(3)})
    roll = photographer.wait_for_photos(3)
    sizes = {p["name"]: len(photographer.api.get(f"/photos/{p['id']}/original").content) for p in roll}
    context = phone_context(browser, base_url, share_sheet=True)
    try:
        page = context.new_page()
        sign_in(page, photographer.credentials)
        page.goto("/albums/roll")
        assert page.evaluate("matchMedia('(pointer: coarse)').matches"), "the test phone must be touch first"

        # From the viewer: an icon button instead of a plain download, handing over the photo as a file.
        page.locator(".photos-gallery .ph-open").first.click()
        viewer = page.locator("dialog.viewer")
        expect(viewer.locator("#viewer-save")).to_be_visible()
        expect(viewer.locator("a.viewer-btn")).to_have_count(0)
        viewer.locator("#viewer-save").click()
        page.wait_for_function("window.__shared.length === 1")
        (shared,) = page.evaluate("window.__shared")[0:1]
        assert len(shared) == 1 and shared[0]["type"] == "image/jpeg"
        assert shared[0]["size"] == sizes[shared[0]["name"]], (
            "the share sheet must get the original, not a derivative"
        )
        expect(viewer.locator("#viewer-save")).to_be_enabled()  # back to idle
        page.keyboard.press("Escape")

        # Through selection (a long press on a phone): disabled until something is picked, then every picked
        # file in one sheet.
        tiles = page.locator(".photos-gallery .ph")
        long_press(page)
        tiles.nth(0).locator(".ph-toggle").click()  # unpicked
        expect(page.locator("#save-photos")).to_be_disabled()
        tiles.nth(0).locator(".ph-toggle").click()
        tiles.nth(2).locator(".ph-toggle").click()
        expect(page.locator("#save-photos")).to_be_enabled()
        page.locator("#save-photos").click()
        page.wait_for_function("window.__shared.length === 2")
        batch = page.evaluate("window.__shared")[1]
        assert len(batch) == 2 and {f["type"] for f in batch} == {"image/jpeg"}
        assert all(f["size"] == sizes[f["name"]] for f in batch)
    finally:
        context.close()


def test_viewer_gestures_are_fluid_and_neighbours_are_preloaded(browser, base_url, photographer):
    """Swipes land on photos already fetched and decoded; drags move the track without waiting for React."""
    count = 7
    photographer.camera.upload({f"DSC0090{i}.JPG": unique_jpeg(900 + i) for i in range(count)})
    roll = photographer.wait_for_photos(count)
    ids = [p["id"] for p in roll]  # gallery order
    context = phone_context(browser, base_url)
    try:
        page = context.new_page()
        sign_in(page, photographer.credentials)
        page.goto("/albums/roll")
        expect(page.locator(".photos-gallery .ph")).to_have_count(count)

        requested: list[str] = []
        page.on("request", lambda r: requested.append(r.url))

        def fetched(i: int) -> bool:
            return any(f"/api/photos/{ids[i]}/web" in u for u in requested)

        page.locator(".photos-gallery .ph-open").first.click()
        viewer = page.locator("dialog.viewer")
        # The current photo, its neighbour and three more ahead are fetched; the sixth is not yet.
        for i in range(0, 5):
            wait_for(lambda i=i: fetched(i), f"web size of photo {i} to be preloaded", timeout=15)
        assert not fetched(5) and not fetched(6), "photos far beyond the neighbours must not be fetched yet"

        # The neighbour is a real, decoded image before the finger arrives.
        neighbour = viewer.locator(".viewer-slide:not(.is-current) img.viewer-img")
        expect(neighbour).to_have_count(1)
        wait_for(
            lambda: neighbour.evaluate("i => i.complete && i.naturalWidth > 0"),
            "neighbour decoded",
            timeout=15,
        )

        # Mid-drag: the track follows the finger (compositor transform), the counter has not moved.
        finger = Finger(page, -150)
        finger.down()
        finger.move(-150)
        moved = viewer.locator(".viewer-track").evaluate("el => getComputedStyle(el).transform")
        assert moved not in ("none", "matrix(1, 0, 0, 1, 0, 0)"), "the track did not follow the finger"
        expect(viewer.locator(".viewer-pos")).to_contain_text("1")
        finger.up()  # short of the threshold? 150 px of 390: either way it must settle, never stick
        page.wait_for_function(
            "() => document.querySelector('dialog.viewer .viewer-track').getAnimations().length === 0"
        )

        # A run of swipes: frames never freeze, and each swipe lands without a new fetch of its photo.
        page.evaluate(
            """() => { window.__gap = 0; let last = performance.now();
              const tick = (now) => { window.__gap = Math.max(window.__gap, now - last); last = now; window.__raf = requestAnimationFrame(tick); };
              window.__raf = requestAnimationFrame(tick); }"""
        )
        position = int(re.search(r"\d+", viewer.locator(".viewer-pos").inner_text()).group())
        for _ in range(3):
            before = len(requested)
            swipe(page, -260)
            position += 1
            expect(viewer.locator(".viewer-pos")).to_contain_text(str(position))
            page.wait_for_function(
                "() => { const i = document.querySelector('dialog.viewer .is-current img.viewer-img'); return i.complete && i.naturalWidth > 0; }"
            )
            new = [u for u in requested[before:] if f"/api/photos/{ids[position - 1]}/web" in u]
            assert not new, f"photo {position} was fetched again on landing: it should have been preloaded"
        gap = page.evaluate("() => { cancelAnimationFrame(window.__raf); return window.__gap; }")
        assert gap < 400, f"the page froze for {gap:.0f} ms while swiping through photos"

        # Moving ahead keeps warming: by now the last photos are in.
        for i in range(position - 1, count):
            wait_for(lambda i=i: fetched(i), f"web size of photo {i} to be preloaded", timeout=15)
        # And back: still a swipe, still no jump.
        swipe(page, 260)
        expect(viewer.locator(".viewer-pos")).to_contain_text(str(position - 1))
    finally:
        context.close()


def photo_scale(page: Page) -> float:
    """The zoom of the photo on screen, once it has stopped moving."""
    page.wait_for_function(
        "() => document.querySelector('dialog.viewer .is-current img.viewer-img').getAnimations().length === 0"
    )
    return page.locator("dialog.viewer .is-current img.viewer-img").evaluate(
        "i => new DOMMatrixReadOnly(getComputedStyle(i).transform).a"
    )


def test_desktop_zooms_by_click_wheel_and_keys_and_loads_the_original(page: Page, photographer):
    photographer.camera.upload({f"DSC0100{i}.JPG": unique_jpeg(1000 + i) for i in range(2)})
    photographer.wait_for_photos(2)
    sign_in(page, photographer.credentials)
    page.goto("/albums/roll")
    page.locator(".photos-gallery .ph-open").first.click()
    viewer = page.locator("dialog.viewer")
    image = viewer.locator(".is-current img.viewer-img")
    wait_for(lambda: image.evaluate("i => i.complete && i.naturalWidth > 0"), "the photo", timeout=15)
    pill = viewer.locator(".viewer-zoom")
    expect(pill.locator("[data-zoom-out]")).to_be_disabled()
    expect(viewer.locator(".viewer-full")).to_have_count(0)  # the original waits for a zoom

    image.click()
    expect(viewer).to_have_attribute("data-zoomed", "")
    assert photo_scale(page) >= 2.4
    expect(viewer.locator(".viewer-full")).to_have_count(1)
    expect(viewer.locator(".viewer-nav.next")).to_be_hidden()

    # The arrows move the zoomed photo instead of browsing; Escape fits it again, then closes.
    position = viewer.locator(".viewer-pos").inner_text()
    page.keyboard.press("ArrowRight")
    expect(viewer.locator(".viewer-pos")).to_have_text(position)
    page.keyboard.press("Escape")
    expect(viewer).not_to_have_attribute("data-zoomed", "")
    assert photo_scale(page) == 1
    expect(viewer).to_have_attribute("open", "")

    page.keyboard.press("+")
    assert photo_scale(page) > 1
    pill.locator(".viewer-zoom-level").click()
    assert photo_scale(page) == 1

    image.hover()
    page.mouse.wheel(0, -200)
    expect(viewer).to_have_attribute("data-zoomed", "")
    zoomed = photo_scale(page)
    pill.locator("[data-zoom-in]").click()
    assert photo_scale(page) > zoomed

    # Browsing starts from a fitted photo.
    page.keyboard.press("0")
    page.keyboard.press("ArrowRight")
    expect(viewer.locator(".viewer-pos")).not_to_have_text(position)
    expect(viewer.locator(".viewer-full")).to_have_count(0)
    assert photo_scale(page) == 1
    page.keyboard.press("Escape")
    expect(viewer).to_have_count(0)


def test_phone_zooms_by_pinch_and_double_tap(browser, base_url, photographer):
    """While a photo is zoomed, a finger moves it: no browsing, no closing."""
    photographer.camera.upload({f"DSC0110{i}.JPG": unique_jpeg(1100 + i) for i in range(2)})
    photographer.wait_for_photos(2)
    context = phone_context(browser, base_url)
    try:
        page = context.new_page()
        sign_in(page, photographer.credentials)
        page.goto("/albums/roll")
        page.locator(".photos-gallery .ph-open").first.click()
        viewer = page.locator("dialog.viewer")
        image = viewer.locator(".is-current img.viewer-img")
        wait_for(lambda: image.evaluate("i => i.complete && i.naturalWidth > 0"), "the photo", timeout=15)
        pill = viewer.locator(".viewer-zoom")
        expect(pill).to_be_hidden()
        position = viewer.locator(".viewer-pos").inner_text()

        pinch(page, 80, 240)
        expect(viewer).to_have_attribute("data-zoomed", "")
        assert photo_scale(page) > 2
        expect(pill).to_be_visible()

        swipe(page, dx=-260)
        swipe(page, dy=400)
        expect(viewer.locator(".viewer-pos")).to_have_text(position)
        expect(viewer).to_have_attribute("open", "")
        assert horizontal_overflow(page) <= 0

        pinch(page, 300, 40)
        expect(viewer).not_to_have_attribute("data-zoomed", "")
        assert photo_scale(page) == 1

        double_tap(page)
        expect(viewer).to_have_attribute("data-zoomed", "")
        double_tap(page)
        expect(viewer).not_to_have_attribute("data-zoomed", "")

        # Fitted again: swipes browse.
        swipe(page, dx=-260)
        expect(viewer.locator(".viewer-pos")).not_to_have_text(position)
    finally:
        context.close()
