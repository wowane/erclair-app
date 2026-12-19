"use client";

import { type RefObject, useEffect } from "react";

import { addSample, EASE, reducedMotion, type Sample, sheetAway, sheetPull, speed } from "@/lib/gestures";

/** A `dialog.modal` shown as a bottom sheet (phones): pull it down from its top to put it away.
 *
 *  The sheet follows the finger straight on the DOM, with no React render. Touch events rather than pointer
 *  events: a sheet taller than the screen keeps scrolling, and only a pull from its top is taken from the browser. */
export function useSheetDismiss(ref: RefObject<HTMLDialogElement | null>) {
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    let drag: { x: number; y: number; dy: number; active: boolean; samples: Sample[] } | null = null;
    let leaving: number | undefined;

    function settle(transform: string, ms: number) {
      if (!el) return;
      el.style.transition = reducedMotion() ? "none" : `transform ${ms}ms ${EASE}`;
      el.style.transform = transform;
    }

    // However it closed, the next opening starts from a clean sheet.
    function reset() {
      window.clearTimeout(leaving);
      leaving = undefined;
      drag = null;
      el?.classList.remove("is-swiped-away");
      el?.style.removeProperty("transition");
      el?.style.removeProperty("transform");
    }

    function start(e: TouchEvent) {
      // A second finger is not this gesture: put the sheet back.
      if (drag?.active) settle("", 260);
      drag = null;
      const phone = window.matchMedia("(max-width: 719px)").matches;
      if (!el || !phone || leaving !== undefined || e.touches.length !== 1 || el.scrollTop > 0) return;
      const { clientX: x, clientY: y } = e.touches[0];
      drag = { x, y, dy: 0, active: false, samples: [[e.timeStamp, 0, y]] };
    }

    function move(e: TouchEvent) {
      if (!drag || !el) return;
      const { clientX, clientY } = e.touches[0];
      const dy = clientY - drag.y;
      // Under the slop, hold the browser back on a downward move: once it scrolls, the gesture is lost.
      if (!drag.active) {
        const pull = sheetPull(clientX - drag.x, dy);
        if (pull === "other") {
          drag = null;
          return;
        }
        if (dy > 0 && e.cancelable) e.preventDefault();
        if (pull === "undecided") return;
        drag.active = true;
      } else if (e.cancelable) e.preventDefault();
      drag.dy = Math.max(0, dy);
      addSample(drag.samples, [e.timeStamp, 0, clientY]);
      el.style.transition = "none";
      el.style.transform = `translate3d(0, ${drag.dy}px, 0)`;
    }

    function end(e: TouchEvent) {
      const d = drag;
      drag = null;
      if (!d?.active || !el) return;
      const away = e.type === "touchend" && sheetAway(d.dy, speed(d.samples, e.timeStamp, 2));
      if (!away) return settle("", 260);
      if (reducedMotion()) return el.close();
      el.classList.add("is-swiped-away"); // fades the backdrop with the sheet
      settle("translate3d(0, 100%, 0)", 200);
      leaving = window.setTimeout(() => el.close(), 200);
    }

    el.addEventListener("touchstart", start, { passive: true });
    el.addEventListener("touchmove", move, { passive: false });
    el.addEventListener("touchend", end);
    el.addEventListener("touchcancel", end);
    el.addEventListener("close", reset);
    return () => {
      reset();
      el.removeEventListener("touchstart", start);
      el.removeEventListener("touchmove", move);
      el.removeEventListener("touchend", end);
      el.removeEventListener("touchcancel", end);
      el.removeEventListener("close", reset);
    };
  }, [ref]);
}
