"use client";

import { useRef } from "react";

import { addSample, reducedMotion, type Sample, SLOP, speed } from "@/lib/gestures";
import { clampPan, elastic, type Frame, isZoomed, settle, type View, zoomAt } from "@/lib/zoom";

const DOUBLE_TAP_MS = 300;
const DOUBLE_TAP_REACH = 32;
/** Momentum after a pan: speed kept per millisecond, and the speed under which it stops (px/ms). */
const FRICTION = 0.995;
const STILL = 0.02;

export type Point = { x: number; y: number };
type Gesture =
  | { kind: "tap"; from: Point; onPhoto: boolean }
  | { kind: "pan"; from: Point; view: View; onPhoto: boolean; moved: boolean; samples: Sample[] }
  | { kind: "pinch"; mid: Point; distance: number; view: View }
  /** What is left of a pinch that ended on the fitted photo: the remaining finger does nothing. */
  | { kind: "spent" };

/** What the gestures act on (`useZoom`). */
type Target = {
  dialog: React.RefObject<HTMLDialogElement | null>;
  /** The last view written, and the one on screen right now (mid-animation included). */
  view: () => View;
  current: () => View;
  measure: () => { f: Frame; max: number } | null;
  anchor: (p: Point, f: Frame) => Point;
  apply: (v: View, ms?: number) => void;
  /** Click or double tap: zoom in there, or back to fit. */
  toggle: (at: Point) => void;
  busy: () => boolean;
  onZoom: () => void;
};

/** The pointers on a zoomable photo: pinch, drag with momentum, click and double tap. The handlers answer
 *  `true` when the gesture is theirs; a swipe over a fitted photo is left to the viewer. */
export function useZoomGestures({ dialog, view, current, measure, anchor, apply, toggle, busy, onZoom }: Target) {
  const pointers = useRef(new Map<number, Point>());
  const gesture = useRef<Gesture | null>(null);
  const lastTap = useRef<(Point & { time: number }) | null>(null);
  const fling = useRef(0);

  function stop() {
    window.cancelAnimationFrame(fling.current);
    fling.current = 0;
  }

  /** Another photo is on screen. */
  function forget() {
    stop();
    gesture.current = null;
    pointers.current.clear();
    dialog.current?.removeAttribute("data-panning");
  }

  /** The photo keeps gliding after a flick, and stops at its edges. */
  function glide(vx: number, vy: number) {
    let last = performance.now();
    const tick = (now: number) => {
      const m = measure();
      if (!m) return;
      const dt = Math.min(now - last, 32);
      last = now;
      const v = view();
      const next = clampPan({ scale: v.scale, x: v.x + vx * dt, y: v.y + vy * dt }, m.f);
      vx = next.x === v.x ? 0 : vx * FRICTION ** dt;
      vy = next.y === v.y ? 0 : vy * FRICTION ** dt;
      apply(next);
      fling.current = Math.hypot(vx, vy) > STILL ? window.requestAnimationFrame(tick) : 0;
    };
    fling.current = window.requestAnimationFrame(tick);
  }

  const spread = () => {
    const [a, b] = [...pointers.current.values()] as [Point, Point];
    return { mid: { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 }, distance: Math.hypot(a.x - b.x, a.y - b.y) };
  };

  const capture = (e: React.PointerEvent, id: number) => {
    try {
      e.currentTarget.setPointerCapture(id);
    } catch {
      // The pointer is already gone: the up / cancel event ends the gesture anyway.
    }
  };

  const startPan = (from: Point, time: number, onPhoto: boolean, moved = false): Gesture => ({
    kind: "pan",
    from,
    view: view(),
    onPhoto,
    moved,
    samples: [[time, from.x, from.y]],
  });

  function onPointerDown(e: React.PointerEvent): boolean {
    if (e.button !== 0 || (e.target as Element).closest("button")) return false;
    // A new primary pointer starts afresh, whatever was left behind.
    if (e.isPrimary) pointers.current.clear();
    if (busy() || !measure()) return false;
    const at = { x: e.clientX, y: e.clientY };
    pointers.current.set(e.pointerId, at);
    if (pointers.current.size === 2) {
      stop();
      for (const id of pointers.current.keys()) capture(e, id);
      const v = current();
      apply(v);
      gesture.current = { kind: "pinch", ...spread(), view: v };
      lastTap.current = null;
      onZoom();
      return true;
    }
    if (pointers.current.size > 2) return true;
    const onPhoto = (e.target as Element).matches("img.viewer-img");
    // Where the photo is heading: a swipe right after zooming out must browse, even mid-animation.
    if (isZoomed(view())) {
      stop();
      capture(e, e.pointerId);
      gesture.current = startPan(at, e.timeStamp, onPhoto);
      return true;
    }
    gesture.current = { kind: "tap", from: at, onPhoto };
    return false;
  }

  function onPointerMove(e: React.PointerEvent): boolean {
    const g = gesture.current;
    if (!g || !pointers.current.has(e.pointerId)) return false;
    const at = { x: e.clientX, y: e.clientY };
    pointers.current.set(e.pointerId, at);
    if (g.kind === "tap") {
      if (Math.hypot(at.x - g.from.x, at.y - g.from.y) >= SLOP) gesture.current = null; // a swipe
      return false;
    }
    const m = measure();
    if (!m || g.kind === "spent") return true;
    if (g.kind === "pinch") {
      if (pointers.current.size < 2) return true;
      const now = spread();
      const a = anchor(g.mid, m.f);
      const v = zoomAt(g.view, g.view.scale * (now.distance / Math.max(g.distance, 1)), a.x, a.y);
      apply(elastic({ ...v, x: v.x + now.mid.x - g.mid.x, y: v.y + now.mid.y - g.mid.y }, m.f, m.max));
      return true;
    }
    const dx = at.x - g.from.x;
    const dy = at.y - g.from.y;
    if (!g.moved && Math.hypot(dx, dy) < SLOP) return true;
    // A drag catches a photo still animating where it is; a tap lets it finish.
    if (!g.moved) g.view = current();
    g.moved = true;
    dialog.current?.setAttribute("data-panning", "");
    addSample(g.samples, [e.timeStamp, at.x, at.y]);
    apply(elastic({ scale: g.view.scale, x: g.view.x + dx, y: g.view.y + dy }, m.f, m.max));
    return true;
  }

  /** A press that did not move: a click zooms with a mouse, two taps in a row with a finger. */
  function tapped(e: React.PointerEvent, onPhoto: boolean) {
    const at = { x: e.clientX, y: e.clientY };
    const zoomed = isZoomed(view());
    if (!onPhoto && !zoomed) return;
    if (e.pointerType === "mouse") return toggle(at);
    const previous = lastTap.current;
    const double =
      previous &&
      e.timeStamp - previous.time < DOUBLE_TAP_MS &&
      Math.hypot(at.x - previous.x, at.y - previous.y) < DOUBLE_TAP_REACH;
    lastTap.current = double ? null : { ...at, time: e.timeStamp };
    if (double) toggle(at);
  }

  function onPointerEnd(e: React.PointerEvent): boolean {
    const g = gesture.current;
    if (!pointers.current.delete(e.pointerId) || !g) return false;
    const up = e.type === "pointerup";
    if (g.kind === "tap") {
      gesture.current = null;
      if (up) tapped(e, g.onPhoto);
      return false;
    }
    const m = measure();
    const [left] = pointers.current.values();
    if (g.kind === "pinch" && m) {
      if (pointers.current.size >= 2) {
        gesture.current = { kind: "pinch", ...spread(), view: current() };
        return true;
      }
      const a = anchor(g.mid, m.f);
      const rest = settle(view(), m.f, m.max, a.x, a.y);
      // One finger stays on a zoomed photo: it carries on as a pan.
      if (left && isZoomed(rest)) {
        apply(rest);
        gesture.current = startPan(left, e.timeStamp, false, true);
      } else {
        apply(rest, 260);
        gesture.current = left ? { kind: "spent" } : null;
      }
      return true;
    }
    gesture.current = null;
    dialog.current?.removeAttribute("data-panning");
    if (g.kind !== "pan" || !m) return true;
    if (!g.moved) {
      if (up) tapped(e, g.onPhoto);
      return true;
    }
    const rest = settle(view(), m.f, m.max);
    const inside = rest.x === view().x && rest.y === view().y;
    const vx = speed(g.samples, e.timeStamp, 1);
    const vy = speed(g.samples, e.timeStamp, 2);
    if (!inside) apply(rest, 260);
    else if (up && !reducedMotion() && Math.hypot(vx, vy) > 0.2) glide(vx, vy);
    return true;
  }

  return { stop, forget, touching: () => pointers.current.size > 0, onPointerDown, onPointerMove, onPointerEnd };
}
