/** Touch gestures of the photo viewer: thresholds and the pure maths. The viewer applies them straight to the DOM
 *  (no React render while a finger drags), so nothing here holds state. */

export const EASE = "cubic-bezier(0.22, 0.61, 0.36, 1)";
/** Movement before a touch counts as a drag, and the axis is decided. */
export const SLOP = 8;
/** A release past this share of the width, or flicked faster than this (px/ms), moves on. */
export const COMMIT_SHARE = 0.22;
export const FLICK = 0.35;
/** Vertical gestures: a pull down past this (px), or a flick faster than this (px/ms), dismisses. */
export const DISMISS = 110;
export const DISMISS_FLICK = 0.5;
/** A swipe up past this (px), or a flick, opens the details; down on the open sheet closes it. */
export const REVEAL = 56;
export const SHEET_CLOSE = 70;
/** A flick faster than this (px/ms) puts the details sheet away or opens it. */
export const SHEET_FLICK = 0.4;

/** One reading of a finger: time (ms), x and y (px). */
export type Sample = [time: number, x: number, y: number];
const SAMPLES_KEPT = 6;

/** Adds a reading, keeping only the latest few (enough for the speed). */
export function addSample(samples: Sample[], sample: Sample): void {
  samples.push(sample);
  if (samples.length > SAMPLES_KEPT) samples.shift();
}

/** Speed (px/ms, signed) over the last ~100 ms of a gesture, along x (`1`) or y (`2`). */
export function speed(samples: Sample[], now: number, axis: 1 | 2): number {
  const recent = samples.filter((s) => now - s[0] < 100);
  const a = recent[0] ?? samples[0];
  const b = recent.at(-1) ?? samples.at(-1);
  if (!a || !b) return 0;
  return b[0] > a[0] ? (b[axis] - a[axis]) / (b[0] - a[0]) : 0;
}

/** Past the first or last photo the track follows the finger less and less (an elastic edge). */
export const rubber = (dx: number, width: number) => (dx * width * 0.5) / (width * 0.5 + Math.abs(dx) * 1.5);

/** What a finger that moved by (dx, dy) on a bottom sheet is doing: pulling it down, going somewhere else
 *  (scrolling up or sideways), or not saying yet. */
export function sheetPull(dx: number, dy: number): "pull" | "other" | "undecided" {
  if (dy < -SLOP || (Math.abs(dx) > SLOP && Math.abs(dx) > dy)) return "other";
  return dy < SLOP ? "undecided" : "pull";
}

/** A sheet released `dy` px down, moving at `velocity` px/ms (positive downwards), is put away. */
export const sheetAway = (dy: number, velocity: number) => dy > SHEET_CLOSE || velocity > SHEET_FLICK;

// -- the device ----------------------------------------------------------------------

/** A confirmation dialog is open over the viewer: arrows and swipes must not browse under it. */
export const confirming = () => document.querySelector("dialog.modal[open]") !== null;
export const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
/** Wide screens show the details beside the photo instead of in a sheet. */
export const wide = () => window.matchMedia("(min-width: 1100px)").matches;
/** Pinched in: the finger pans the photo, so none of our gestures apply. */
export const zoomed = () => (window.visualViewport?.scale ?? 1) > 1.02;
