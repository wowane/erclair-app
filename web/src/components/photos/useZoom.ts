"use client";

import { useEffect, useLayoutEffect, useRef } from "react";

import { perLocale } from "@/i18n";
import { EASE, reducedMotion } from "@/lib/gestures";
import { clampPan, FIT, type Frame, isZoomed, maxScale, quickScale, settle, type View, zoomAt } from "@/lib/zoom";
import { useFullImage } from "./useFullImage";
import { type Point, useZoomGestures } from "./useZoomGestures";

/** The viewer's web size: all there is to zoom into when the original cannot be shown (RAW). */
const WEB_PIXELS = 1600;
/** One press of + or -. */
const STEP = 1.6;
/** Arrow keys move a zoomed photo by this share of the stage. */
const NUDGE = 0.2;

type Options = {
  /** The photo on screen: browsing resets the zoom. */
  id: string;
  /** Its width in pixels, when the original can be shown. */
  pixels: number | null;
  /** The original to sharpen a zoomed photo with; none for a RAW. */
  fullSrc?: string;
  /** Gestures wait (a slide is settling, a dialog is open). */
  busy: () => boolean;
  /** The photographer starts looking closer. */
  onZoom: () => void;
};

/** Zoom and pan of the photo on screen: pinch, double tap and drag on touch; click, wheel, trackpad,
 *  drag and keys on a computer.
 *
 *  Everything is written straight to the DOM (the photo's transform, the dialog's `data-zoomed`, the level
 *  in the controls): zooming never renders React. The pointer handlers answer `true` when the gesture is
 *  theirs, so the viewer must not swipe with it. */
export function useZoom(options: Options) {
  const dialog = useRef<HTMLDialogElement>(null);
  const stage = useRef<HTMLDivElement>(null);
  const controls = useRef<HTMLDivElement>(null);
  const view = useRef<View>(FIT);
  // Listeners set up once read the latest options.
  const opts = useRef(options);
  useLayoutEffect(() => {
    opts.current = options;
  });

  const full = useFullImage(controls);

  const photo = () => stage.current?.querySelector<HTMLImageElement>(".is-current img.viewer-img") ?? null;

  function frame(img: HTMLImageElement, box: HTMLElement): Frame {
    return {
      photo: { w: img.offsetWidth, h: img.offsetHeight },
      stage: { w: box.clientWidth, h: box.clientHeight },
      dx: img.offsetLeft + img.offsetWidth / 2 - box.clientWidth / 2,
      dy: img.offsetTop + img.offsetHeight / 2 - box.clientHeight / 2,
    };
  }

  /** The photo on screen, measured, with how far it may be zoomed; nothing for a photo without preview. */
  function measure() {
    const img = photo();
    const box = stage.current;
    if (!img?.offsetWidth || !box) return null;
    const pixels = opts.current.pixels ?? Math.min(WEB_PIXELS, img.naturalWidth || WEB_PIXELS);
    const dpr = window.devicePixelRatio || 1;
    return {
      img,
      f: frame(img, box),
      max: maxScale(pixels, img.offsetWidth, dpr),
      quick: quickScale(pixels, img.offsetWidth, dpr),
    };
  }

  /** A screen point, measured from the fitted photo's centre. */
  function anchor(p: Point, f: Frame): Point {
    const r = stage.current!.getBoundingClientRect();
    return { x: p.x - r.left - r.width / 2 - f.dx, y: p.y - r.top - r.height / 2 - f.dy };
  }

  /** Where the photo is right now, mid-animation included. */
  function current(): View {
    const img = photo();
    const transform = img ? getComputedStyle(img).transform : "none";
    if (transform === "none") return FIT;
    const m = new DOMMatrixReadOnly(transform);
    return { scale: m.a, x: m.e, y: m.f };
  }

  /** Writes a view to the photo (and to its original laid over it), then to the controls. */
  function apply(v: View, ms = 0) {
    view.current = v;
    const img = photo();
    if (!img) return;
    const still = v.scale === 1 && !v.x && !v.y;
    const transition = ms && !reducedMotion() ? `transform ${ms}ms ${EASE}` : "none";
    for (const el of [img, full.element()]) {
      if (!el) continue;
      el.style.transition = transition;
      el.style.transform = still ? "" : `translate3d(${v.x}px, ${v.y}px, 0) scale(${v.scale})`;
    }
    dialog.current?.toggleAttribute("data-zoomed", isZoomed(v));
    sync();
    if (isZoomed(v)) full.show(img, opts.current.fullSrc);
  }

  /** The level and the buttons' state in the controls. */
  function sync() {
    const el = controls.current;
    if (!el) return;
    const { scale } = view.current;
    const max = measure()?.max ?? Number.POSITIVE_INFINITY;
    const level = el.querySelector("[data-zoom-level]");
    if (level) level.textContent = `${formatLevel(Math.max(1, Math.min(scale, max)))}×`;
    el.querySelector("[data-zoom-out]")?.toggleAttribute("disabled", !isZoomed(view.current));
    el.querySelector("[data-zoom-in]")?.toggleAttribute("disabled", scale >= max - 0.01);
  }

  function reset(ms = 0) {
    gestures.stop();
    apply(FIT, ms);
  }

  /** Forget the photo that was on screen: its element stays in the track, as a neighbour. */
  function release() {
    gestures.forget();
    view.current = FIT;
    full.drop();
    for (const img of stage.current?.querySelectorAll<HTMLElement>("img.viewer-img") ?? []) {
      img.style.transition = "";
      img.style.transform = "";
    }
    dialog.current?.removeAttribute("data-zoomed");
    sync();
  }

  /** Animated zoom to `scale` around a screen point (the middle of the stage without one). */
  function zoomTo(scale: number, at?: Point, ms = 280) {
    const m = measure();
    if (!m) return;
    gestures.stop();
    const from = current();
    const a = at ? anchor(at, m.f) : { x: -m.f.dx, y: -m.f.dy };
    const to = Math.min(m.max, Math.max(1, scale));
    if (isZoomed({ ...from, scale: to })) opts.current.onZoom();
    apply(settle(zoomAt(from, to, a.x, a.y), m.f, m.max), ms);
  }

  function toggle(at: Point) {
    const m = measure();
    if (m) zoomTo(isZoomed(view.current) ? 1 : m.quick, at);
  }

  const gestures = useZoomGestures({
    dialog,
    view: () => view.current,
    current,
    measure,
    anchor,
    apply,
    toggle,
    busy: () => opts.current.busy(),
    onZoom: () => opts.current.onZoom(),
  });

  // -- keys, wheel, trackpad -------------------------------------------------------

  /** `+` `-` `0`, and on a zoomed photo the arrows (move) and Escape (back to fit). */
  function onKey(e: KeyboardEvent): boolean {
    if (e.metaKey || e.ctrlKey || e.altKey || !measure()) return false;
    const zoomed = isZoomed(view.current);
    if (e.key === "+" || e.key === "=") zoomTo(view.current.scale * STEP);
    else if (e.key === "-") zoomTo(view.current.scale / STEP);
    else if (e.key === "0" || (zoomed && e.key === "Escape")) reset(260);
    else if (zoomed && e.key.startsWith("Arrow")) {
      const m = measure()!;
      const v = view.current;
      const x = e.key === "ArrowLeft" ? 1 : e.key === "ArrowRight" ? -1 : 0;
      const y = e.key === "ArrowUp" ? 1 : e.key === "ArrowDown" ? -1 : 0;
      apply(clampPan({ scale: v.scale, x: v.x + x * m.f.stage.w * NUDGE, y: v.y + y * m.f.stage.h * NUDGE }, m.f), 180);
    } else return false;
    e.preventDefault(); // Escape must not close the viewer yet
    return true;
  }

  // Native listeners: React's are passive, and the page must not zoom or scroll under the photo.
  useEffect(() => {
    const box = stage.current;
    if (!box) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      if (opts.current.busy()) return;
      // A trackpad pinch arrives as a wheel with `ctrlKey` and small deltas. Lines count as 16 px.
      const delta = e.deltaY * (e.deltaMode === 1 ? 16 : 1);
      const capped = Math.max(-60, Math.min(60, delta));
      zoomTo(view.current.scale * Math.exp(-capped * (e.ctrlKey ? 0.012 : 0.004)), { x: e.clientX, y: e.clientY }, 0);
    };
    // Safari on a Mac reports a trackpad pinch with its own gesture events.
    let from = 1;
    const onGesture = (e: Event) => {
      e.preventDefault();
      if (gestures.touching() || opts.current.busy()) return; // a touch screen: the pointers do it
      const g = e as Event & { scale: number; clientX: number; clientY: number };
      if (e.type === "gesturestart") from = view.current.scale;
      else zoomTo(from * g.scale, { x: g.clientX, y: g.clientY }, 0);
    };
    box.addEventListener("wheel", onWheel, { passive: false });
    box.addEventListener("gesturestart", onGesture);
    box.addEventListener("gesturechange", onGesture);
    // A turned phone or a resized window changes the fit: start over from it.
    let size = "";
    const observer = new ResizeObserver(() => {
      const next = `${box.clientWidth}x${box.clientHeight}`;
      if (size && next !== size) {
        reset();
        const img = photo();
        if (img) full.place(img);
      }
      size = next;
    });
    observer.observe(box);
    return () => {
      gestures.stop();
      observer.disconnect();
      box.removeEventListener("wheel", onWheel);
      box.removeEventListener("gesturestart", onGesture);
      box.removeEventListener("gesturechange", onGesture);
    };
  }, []);

  useLayoutEffect(() => {
    release();
  }, [options.id]);

  return {
    dialog,
    stage,
    controls,
    zoomed: () => isZoomed(view.current),
    zoomIn: () => {
      if (!isZoomed(view.current)) {
        const m = measure();
        if (m) zoomTo(m.quick);
      } else zoomTo(view.current.scale * STEP);
    },
    zoomOut: () => zoomTo(view.current.scale / STEP),
    reset: () => reset(260),
    onKey,
    onPointerDown: gestures.onPointerDown,
    onPointerMove: gestures.onPointerMove,
    onPointerEnd: gestures.onPointerEnd,
  };
}

const levelFmt = perLocale((l) => new Intl.NumberFormat(l, { maximumFractionDigits: 1 }));
const formatLevel = (n: number) => levelFmt().format(n);
