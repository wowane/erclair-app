"""Shared helpers of the browser tests (`test_ui_*.py`): sign-in, phone contexts, touch gestures."""

import re

from playwright.sync_api import Page
from stack import Credentials, wait_for

MOBILE = {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True}


def sign_in(page: Page, credentials: Credentials) -> None:
    page.goto("/login")
    page.locator("#login").fill(credentials.login)
    page.locator("#password").fill(credentials.password)
    page.locator("button[type=submit]").click()
    page.wait_for_url(re.compile(r"/(space|admin(/settings/\w+)?)$"))


def horizontal_overflow(page: Page) -> int:
    """Pixels the page scrolls sideways (<= 0 when it fits)."""
    return page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")


class Finger:
    """One finger on the viewer's stage (Chromium touch events): `down`, `move` by steps, `up`."""

    def __init__(self, page: Page, dx: int = 0, dy: int = 0):
        box = page.locator("dialog.viewer .viewer-stage").bounding_box()
        # Start so that a gesture of (dx, dy) is centred on the stage.
        self.x, self.y = box["x"] + box["width"] / 2 - dx / 2, box["y"] + box["height"] / 2 - dy / 2
        self.cdp = page.context.new_cdp_session(page)

    def _send(self, kind: str, points: list[dict]) -> None:
        self.cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

    def down(self) -> None:
        self._send("touchStart", [{"x": self.x, "y": self.y}])

    def move(self, dx: int = 0, dy: int = 0, steps: int = 8) -> None:
        for i in range(1, steps + 1):
            self._send("touchMove", [{"x": self.x + dx * i / steps, "y": self.y + dy * i / steps}])

    def up(self) -> None:
        self._send("touchEnd", [])
        self.cdp.detach()


def long_press(page: Page, index: int = 0) -> None:
    """Hold a finger on the `index`-th photo of the gallery, as a phone does to start selecting with it.

    Touch screens have no "Select" button: the long press is their way in. The release (pointerup then the
    click it produces) must not toggle the photo back. A page still hydrating ignores the press: the finger
    is lifted without a click (which would open the viewer) and the press starts again.
    """

    def press() -> bool:
        return page.evaluate(
            """(index) => new Promise((done) => {
              const el = document.querySelectorAll('.photos-gallery .ph-open')[index];
              const at = {bubbles: true, pointerType: 'touch', clientX: 10, clientY: 10};
              el.dispatchEvent(new PointerEvent('pointerdown', at));
              setTimeout(() => {
                el.dispatchEvent(new PointerEvent('pointerup', at));
                const started = document.querySelector('#gallery-bar') !== null;
                if (started) el.click();
                done(started);
              }, 600);
            })""",
            index,
        )

    wait_for(press, "a long press on a photo to start selecting", timeout=15, every=0.2)


def swipe(page: Page, dx: int = 0, dy: int = 0) -> None:
    """A whole swipe across the viewer: `dx` < 0 towards the next photo, `dy` < 0 up (details), > 0 down (close)."""
    finger = Finger(page, dx, dy)
    finger.down()
    finger.move(dx, dy)
    finger.up()


def drag_down(page: Page, selector: str, dy: int, flick: bool = False) -> None:
    """A finger put near the top of `selector` and moved `dy` px down (< 0: up). It rests a moment before
    lifting, so that only the distance counts; `flick` lifts it at once."""
    box = page.locator(selector).bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + 40
    cdp = page.context.new_cdp_session(page)

    def send(kind: str, at: float | None) -> None:
        points = [] if at is None else [{"x": x, "y": at}]
        cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

    send("touchStart", y)
    for i in range(1, 9):
        send("touchMove", y + dy * i / 8)
    if not flick:
        page.wait_for_timeout(150)  # part of the gesture, not a wait for the app: the finger rests
        send("touchMove", y + dy)
    send("touchEnd", None)
    cdp.detach()


def pinch(page: Page, start: int, end: int) -> None:
    """Two fingers around the middle of the stage, `start` px apart, moving to `end` px apart."""
    box = page.locator("dialog.viewer .viewer-stage").bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    cdp = page.context.new_cdp_session(page)

    def send(kind: str, apart: float | None) -> None:
        points = (
            []
            if apart is None
            else [{"x": x + s * apart / 2, "y": y, "id": i} for i, s in enumerate((-1, 1))]
        )
        cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": points})

    send("touchStart", start)
    for i in range(1, 9):
        send("touchMove", start + (end - start) * i / 8)
    send("touchEnd", None)
    cdp.detach()


def double_tap(page: Page) -> None:
    """Two quick taps in the middle of the stage."""
    for _ in range(2):
        finger = Finger(page)
        finger.down()
        finger.up()


# A share sheet that takes files, as on iOS and Android: records what it was handed instead of opening.
SHARE_SHEET = """
window.__shared = [];
Object.defineProperty(navigator, "canShare", {value: (d) => Boolean(d && d.files && d.files.length), configurable: true});
Object.defineProperty(navigator, "share", {configurable: true, value: async (d) => {
  window.__shared.push(d.files.map((f) => ({name: f.name, type: f.type, size: f.size})));
}});
"""


def phone_context(browser, base_url, share_sheet: bool = False):
    context = browser.new_context(base_url=base_url, **MOBILE)
    if share_sheet:
        context.add_init_script(SHARE_SHEET)
    return context
