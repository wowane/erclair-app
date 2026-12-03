"use client";

import { useEffect, useRef } from "react";

import {
  addSample,
  EASE,
  reducedMotion,
  type Sample,
  SHEET_CLOSE,
  SHEET_FLICK,
  SLOP,
  speed,
  wide,
} from "@/lib/gestures";

type SheetDrag = { y: number; dy: number; active: boolean; samples: Sample[] };

/** The photo viewer's details sheet (phones and tablets): pull it down from its top to put it away.
 *
 *  Like the track, the sheet follows the finger straight on the DOM, with no React render while dragging.
 *  `open` and `key` (the photo on screen) only tell when to measure the sheet again; `onClose` hides it. */
export function useSheetDrag(open: boolean, key: unknown, onClose: () => void) {
  const ref = useRef<HTMLDivElement>(null);
  const drag = useRef<SheetDrag | null>(null);
  const el = () => ref.current?.querySelector<HTMLElement>(".viewer-info") ?? null;

  function onPointerDown(e: React.PointerEvent) {
    const sheet = el();
    if (e.pointerType === "mouse" || !e.isPrimary || wide() || !sheet || sheet.scrollTop > 0) return;
    drag.current = { y: e.clientY, dy: 0, active: false, samples: [[e.timeStamp, 0, e.clientY]] };
  }

  function onPointerMove(e: React.PointerEvent) {
    const d = drag.current;
    const sheet = el();
    if (!d || !sheet) return;
    const dy = e.clientY - d.y;
    if (!d.active) {
      if (dy < -SLOP) {
        drag.current = null;
        return;
      }
      if (dy < SLOP) return;
      d.active = true;
      try {
        (e.target as Element).setPointerCapture(e.pointerId);
      } catch {
        // The pointer is already gone: the up / cancel event ends the drag anyway.
      }
    }
    d.dy = Math.max(0, dy);
    addSample(d.samples, [e.timeStamp, 0, e.clientY]);
    sheet.style.transition = "none";
    sheet.style.transform = `translate3d(0, ${d.dy}px, 0)`;
  }

  function onPointerEnd(e: React.PointerEvent) {
    const d = drag.current;
    const sheet = el();
    drag.current = null;
    if (!d?.active || !sheet) return;
    const away = e.type === "pointerup" && (d.dy > SHEET_CLOSE || speed(d.samples, e.timeStamp, 2) > SHEET_FLICK);
    if (away && !reducedMotion()) {
      sheet.style.transition = `transform 200ms ${EASE}`;
      sheet.style.transform = "translate3d(0, 100%, 0)";
      window.setTimeout(onClose, 180);
    } else if (away) onClose();
    else {
      sheet.style.transition = `transform 260ms ${EASE}`;
      sheet.style.transform = "";
    }
  }

  // A sheet taller than the screen (landscape) scrolls with the finger; a short one is dragged instead.
  useEffect(() => {
    const sheet = el();
    if (sheet) sheet.style.touchAction = sheet.scrollHeight > sheet.clientHeight ? "pan-y" : "none";
  }, [open, key]);

  return {
    ref,
    handlers: { onPointerDown, onPointerMove, onPointerUp: onPointerEnd, onPointerCancel: onPointerEnd },
  };
}
