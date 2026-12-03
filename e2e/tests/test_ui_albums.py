"""Camera roll and album management: delete, remove, move, album actions.

Selectors use ids, roles and structure rather than French copy, so wording changes do not break them.
"""

import re

from playwright.sync_api import expect
from stack import unique_jpeg, unique_portrait_jpeg
from ui import MOBILE, horizontal_overflow, long_press, sign_in, swipe


def test_photographer_deletes_photos_from_the_roll_on_a_phone(
    browser, base_url, photographer, s3, library_bucket
):
    """One photo from the viewer, one through selection: rows and every stored object are gone."""
    photographer.camera.upload({f"DSC0020{i}.JPG": unique_jpeg(200 + i) for i in range(3)})
    photographer.wait_for_photos(3)
    library = f"library/{photographer.id}/"

    def stored() -> int:
        return s3.list_objects_v2(Bucket=library_bucket, Prefix=library).get("KeyCount", 0)

    before = stored()
    context = browser.new_context(base_url=base_url, **MOBILE)
    try:
        page = context.new_page()
        sign_in(page, photographer.credentials)
        page.goto("/albums/roll")
        tiles = page.locator(".photos-gallery .ph")
        expect(tiles).to_have_count(3)

        # Swiping browses: the next photo is already in the track, a short swipe back snaps in place.
        tiles.first.locator(".ph-open").click()
        viewer = page.locator("dialog.viewer")
        first = viewer.locator(".viewer-name").inner_text()
        expect(viewer.locator(".viewer-slide")).to_have_count(2)  # this photo and the next
        swipe(page, -240)
        expect(viewer.locator(".viewer-pos")).to_contain_text("2")
        expect(viewer.locator(".viewer-slide")).to_have_count(3)
        swipe(page, 240)
        expect(viewer.locator(".viewer-name")).to_have_text(first)
        swipe(page, 240)  # nothing before the first photo: the edge gives, then springs back
        expect(viewer.locator(".viewer-name")).to_have_text(first)
        expect(viewer).to_have_attribute("open", "")

        # From the viewer: cancelling keeps it open on the same photo; deleting moves on to the next.
        shown = viewer.locator(".viewer-name").inner_text()
        viewer.locator("#viewer-delete").click()
        page.locator("dialog.modal[open] .actions .btn-ghost").click()
        expect(page.locator("dialog.modal[open]")).to_have_count(0)
        expect(viewer).to_have_attribute("open", "")
        expect(viewer.locator(".viewer-name")).to_have_text(shown)
        viewer.locator("#viewer-delete").click()
        page.locator("dialog.modal[open] .btn-danger-solid").click()
        expect(viewer.locator(".viewer-name")).not_to_have_text(shown)
        expect(viewer.locator(".viewer-pos")).to_contain_text("2")
        page.keyboard.press("Escape")
        expect(tiles).to_have_count(2)

        # A touch screen has no "Select" button: a long press on a photo starts selecting with it, the
        # release does not toggle it back. The selection bar takes the top bar's place, the actions float.
        expect(page.locator("#select-photos")).to_be_hidden()
        long_press(page)
        expect(page.locator("#gallery-bar")).to_be_visible()
        expect(page.locator(".photos-gallery .ph.is-selected")).to_have_count(1)
        page.locator("#select-all").click()
        expect(page.locator(".photos-gallery .ph.is-selected")).to_have_count(2)
        page.locator("#select-all").click()  # now "deselect all"
        expect(page.locator(".photos-gallery .ph.is-selected")).to_have_count(0)
        page.keyboard.press("Escape")
        expect(page.locator("#gallery-bar")).to_have_count(0)
        long_press(page)
        page.locator("#select-cancel").click()
        expect(page.locator("#gallery-bar")).to_have_count(0)

        # Through selection: nothing to delete until a photo is picked; cancelling the confirmation deletes nothing.
        long_press(page)
        tiles.first.locator(".ph-toggle").click()  # unpicked
        expect(page.locator("#delete-photos")).to_be_disabled()
        tiles.first.locator(".ph-toggle").click()
        expect(tiles.first).to_have_class(re.compile(r"\bis-selected\b"))
        page.locator("#delete-photos").click()
        page.locator("dialog.modal[open] .actions .btn-ghost").click()
        expect(tiles).to_have_count(2)
        page.locator("#delete-photos").click()
        page.locator("dialog.modal[open] .btn-danger-solid").click()
        expect(tiles).to_have_count(1)
        expect(page.locator("#gallery-bar")).to_have_count(0)  # back to browsing
        overflow = horizontal_overflow(page)
        assert overflow <= 0, f"roll scrolls horizontally by {overflow}px at 390px"
    finally:
        context.close()

    assert len(photographer.roll()) == 1
    # Original, thumbnail and web size per photo.
    assert stored() == before - 2 * 3


def test_computer_enters_selection_with_the_select_button(page, photographer):
    """With a mouse the header offers "Select" (phones use a long press); leaving selection brings it back."""
    photographer.camera.upload({"DSC00300.JPG": unique_jpeg(300)})
    photographer.wait_for_photos(1)
    sign_in(page, photographer.credentials)
    page.goto("/albums/roll")
    expect(page.locator(".photos-gallery .ph")).to_have_count(1)

    page.locator("#select-photos").click()
    expect(page.locator("#gallery-bar")).to_be_visible()
    expect(page.locator("#select-photos")).to_have_count(0)
    expect(page.locator("#delete-photos")).to_be_disabled()
    page.keyboard.press("Escape")
    expect(page.locator("#gallery-bar")).to_have_count(0)
    expect(page.locator("#select-photos")).to_be_visible()


def test_photographer_removes_photos_from_an_album_without_deleting_them(
    browser, base_url, photographer, s3, library_bucket
):
    """In an album the selection takes photos out (they go back to the roll); only the roll deletes."""
    album = photographer.api.json_call("POST", "/me/albums", {"name": "Séance Léa", "live": True}, expect=201)
    photographer.camera.upload({f"DSC0030{i}.JPG": unique_jpeg(300 + i) for i in range(3)})
    photographer.wait_for_photos(3, album["id"])
    library = f"library/{photographer.id}/"
    before = s3.list_objects_v2(Bucket=library_bucket, Prefix=library).get("KeyCount", 0)

    context = browser.new_context(base_url=base_url, **MOBILE)
    try:
        page = context.new_page()
        sign_in(page, photographer.credentials)
        page.goto(f"/albums/{album['id']}")
        tiles = page.locator(".photos-gallery .ph")
        expect(tiles).to_have_count(3)

        long_press(page)
        expect(page.locator("#delete-photos")).to_have_count(0)  # never a permanent delete here
        tiles.first.locator(".ph-toggle").click()  # unpicked: nothing to remove
        expect(page.locator("#remove-photos")).to_be_disabled()
        tiles.first.locator(".ph-toggle").click()
        page.locator("#remove-photos").click()
        page.locator("dialog.modal[open] .actions .btn-ghost").click()  # cancelling keeps it in the album
        expect(tiles).to_have_count(3)
        page.locator("#remove-photos").click()
        page.locator("dialog.modal[open] .actions .btn:not(.btn-ghost)").click()
        expect(tiles).to_have_count(2)
        expect(page.locator("#gallery-bar")).to_have_count(0)  # back to browsing
    finally:
        context.close()

    assert len(photographer.roll()) == 1
    assert s3.list_objects_v2(Bucket=library_bucket, Prefix=library).get("KeyCount", 0) == before


def test_photographer_moves_roll_photos_into_an_album(browser, base_url, photographer):
    """The roll's selection files photos into an existing album; they leave the roll, nothing is deleted."""
    album = photographer.api.json_call("POST", "/me/albums", {"name": "Séance Léa"}, expect=201)
    photographer.camera.upload({f"DSC0040{i}.JPG": unique_jpeg(400 + i) for i in range(3)})
    photographer.wait_for_photos(3)

    context = browser.new_context(base_url=base_url, **MOBILE)
    try:
        page = context.new_page()
        sign_in(page, photographer.credentials)
        page.goto("/albums/roll")
        tiles = page.locator(".photos-gallery .ph")
        expect(tiles).to_have_count(3)

        long_press(page)
        tiles.first.locator(".ph-toggle").click()  # unpicked: nothing to move
        expect(page.locator("#move-photos")).to_be_disabled()
        tiles.first.locator(".ph-toggle").click()
        tiles.nth(1).locator(".ph-toggle").click()
        page.locator("#move-photos").click()
        page.locator("#move-dialog[open] .album-picker .btn").first.click()
        expect(tiles).to_have_count(1)
        expect(page.locator("#gallery-bar")).to_have_count(0)  # back to browsing
    finally:
        context.close()

    assert len(photographer.roll()) == 1
    photographer.wait_for_photos(2, album["id"])


def test_album_actions_fit_one_line_on_a_phone(browser, base_url, photographer):
    """Share and live stay at hand; rename and delete sit behind the "more" menu, delete confirmed."""
    album = photographer.api.json_call("POST", "/me/albums", {"name": "Séance Léa"}, expect=201)
    context = browser.new_context(base_url=base_url, **MOBILE)
    try:
        page = context.new_page()
        sign_in(page, photographer.credentials)
        page.goto(f"/albums/{album['id']}")
        share, more = page.locator("#share-album"), page.locator("#album-more")
        expect(share).to_be_visible()
        assert share.bounding_box()["y"] == more.bounding_box()["y"]  # one line
        expect(page.locator("#album-delete")).to_be_hidden()

        more.click()
        page.locator("#album-delete").click()
        page.locator("dialog[open] .actions .btn-ghost").click()  # cancelling keeps the album
        expect(page).to_have_url(re.compile(rf"/albums/{album['id']}$"))
        more.click()
        page.locator("#album-delete").click()
        page.locator("dialog[open] .actions .btn-danger-solid").click()
        expect(page).to_have_url(re.compile(r"/albums$"))
    finally:
        context.close()


def test_album_tiles_show_no_light_edge_around_portrait_photos_on_a_phone(browser, base_url, photographer):
    """The photo covers its whole tile and nothing light is painted under it: Safari bled the tile's background
    into the rounded bottom corners of portrait photos."""
    album = photographer.api.json_call("POST", "/me/albums", {"name": "Portraits", "live": True}, expect=201)
    photographer.camera.upload(
        {
            "DSC03001.JPG": unique_portrait_jpeg(),
            "DSC03002.JPG": unique_jpeg(300),
            "DSC03003.JPG": unique_portrait_jpeg(),
        }
    )
    photographer.wait_for_photos(3, album=album["id"])
    context = browser.new_context(base_url=base_url, **MOBILE)
    try:
        page = context.new_page()
        sign_in(page, photographer.credentials)
        page.goto(f"/albums/{album['id']}")
        expect(page.locator(".photos-gallery .ph img.loaded")).to_have_count(3)
        tiles = page.evaluate(
            """() => [...document.querySelectorAll('.photos-gallery .ph')].map((tile) => {
              const box = tile.getBoundingClientRect();
              const gap = (sel) => {
                const inner = tile.querySelector(sel).getBoundingClientRect();
                return Math.max(Math.abs(inner.width - box.width), Math.abs(inner.height - box.height));
              };
              const style = getComputedStyle(tile);
              return { open: gap('.ph-open'), img: gap('img'), paint: [style.backgroundColor, style.backgroundImage] };
            })"""
        )
        for tile in tiles:
            assert tile["open"] < 0.5 and tile["img"] < 0.5, f"a photo does not cover its tile: {tiles}"
            assert tile["paint"] == ["rgba(0, 0, 0, 0)", "none"], f"a tile paints under its photo: {tiles}"
        # The document carries the page colour (Safari shows it under its toolbar), night once a photo is open.
        backgrounds = (
            "() => [document.documentElement, document.body].map((e) => getComputedStyle(e).backgroundColor)"
        )
        html, body = page.evaluate(backgrounds)
        assert html == body, f"the document and the page differ: {html} vs {body}"
        page.locator(".photos-gallery .ph .ph-open").first.click()
        expect(page.locator("dialog.viewer[open]")).to_be_visible()
        # iOS 26 Safari fills behind the page's rounded corners with the body's colour: both turn night.
        assert page.evaluate(backgrounds) == ["rgb(24, 36, 26)", "rgb(24, 36, 26)"]
        # A pull to dismiss gives the page its colour back as it shows through.
        page.locator("dialog.viewer").evaluate("(d) => d.toggleAttribute('data-leaving', true)")
        assert page.evaluate(backgrounds) == [html, body]
    finally:
        context.close()
