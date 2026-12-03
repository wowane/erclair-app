/** Zooming a photo in the viewer: the pure maths. `useZoom` applies it straight to the DOM.
 *
 *  A view is a CSS transform of the fitted photo, around its centre: `scale` 1 is "fit to the screen",
 *  `x` / `y` move it (px). */

export type View = { scale: number; x: number; y: number };
export type Size = { w: number; h: number };
/** The fitted photo inside the stage: its size, and how far its centre sits from the stage's (px). */
export type Frame = { photo: Size; stage: Size; dx: number; dy: number };

export const FIT: View = { scale: 1, x: 0, y: 0 };
/** Below this a photo counts as fitted: swipes browse again. */
export const FITTED = 1.02;
/** A click or a double tap zooms at least this much. */
const QUICK = 2.5;
const MIN_MAX = 4;
const MAX_MAX = 12;
/** Past the actual pixels, up to this many screen pixels per photo pixel. */
const OVERSAMPLE = 2;

export const isZoomed = (v: View) => v.scale > FITTED;

/** The scale at which one photo pixel covers one screen pixel. */
const actualPixels = (pixels: number, fitted: number, dpr: number) => (fitted > 0 ? pixels / (fitted * dpr) : 1);

/** How far one may zoom into a photo `pixels` wide, shown `fitted` CSS px wide. */
export const maxScale = (pixels: number, fitted: number, dpr: number) =>
  Math.min(MAX_MAX, Math.max(MIN_MAX, actualPixels(pixels, fitted, dpr) * OVERSAMPLE));

/** Where a click or a double tap goes: the actual pixels, within reason. */
export const quickScale = (pixels: number, fitted: number, dpr: number) =>
  Math.min(maxScale(pixels, fitted, dpr), Math.max(QUICK, actualPixels(pixels, fitted, dpr)));

/** Zoom to `scale` keeping the point (`ax`, `ay`), measured from the fitted photo's centre, where it is. */
export function zoomAt(v: View, scale: number, ax: number, ay: number): View {
  const k = scale / v.scale;
  return { scale, x: ax - (ax - v.x) * k, y: ay - (ay - v.y) * k };
}

/** The translations allowed on one axis: edges never come inside the stage; a photo narrower than it stays put. */
function range(size: number, room: number, offset: number): [number, number] {
  const spare = (size - room) / 2;
  return spare > 0 ? [Math.min(0, -spare - offset), Math.max(0, spare - offset)] : [0, 0];
}

const within = (n: number, [min, max]: [number, number]) => Math.min(max, Math.max(min, n));

const ranges = (scale: number, f: Frame) => ({
  x: range(f.photo.w * scale, f.stage.w, f.dx),
  y: range(f.photo.h * scale, f.stage.h, f.dy),
});

/** The view brought back inside the stage (the scale is taken as is). */
export function clampPan(v: View, f: Frame): View {
  const r = ranges(v.scale, f);
  return { scale: v.scale, x: within(v.x, r.x), y: within(v.y, r.y) };
}

/** A resting view: scale between fit and `max`, photo inside the stage. */
export function settle(v: View, f: Frame, max: number, ax = 0, ay = 0): View {
  const scale = Math.min(max, Math.max(1, v.scale));
  if (scale <= FITTED) return FIT;
  return clampPan(scale === v.scale ? v : zoomAt(v, scale, ax, ay), f);
}

/** Share of a movement past a limit that still shows (an elastic edge). */
const GIVE = 0.35;

/** What a finger may do mid-gesture: past the limits the photo follows, but less. */
export function elastic(v: View, f: Frame, max: number): View {
  let scale = v.scale;
  if (scale > max) scale = max * (scale / max) ** GIVE;
  else if (scale < 1) scale = scale ** GIVE;
  const r = ranges(scale, f);
  const give = (n: number, axis: [number, number]) => within(n, axis) + (n - within(n, axis)) * GIVE;
  return { scale, x: give(v.x, r.x), y: give(v.y, r.y) };
}
