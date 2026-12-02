/** Geometry of the profile photo cropper: a square viewport over an image that can be zoomed and dragged.
 *  The image is centred on the viewport at zoom 1 and always covers it; `x`/`y` move its centre (px). */

export const AVATAR_PX = 512;
export const ZOOM_MAX = 4;

export type Crop = { zoom: number; x: number; y: number };

/** Scale (display px per source px) at which the image just covers the viewport. */
export const baseScale = (w: number, h: number, viewport: number) => viewport / Math.min(w, h);

export const clamp = (v: number, min: number, max: number) => Math.min(max, Math.max(min, v));

/** Keep the image covering the viewport: no empty edge can be dragged into view. */
export function clampCrop(c: Crop, w: number, h: number, viewport: number): Crop {
  const zoom = clamp(c.zoom, 1, ZOOM_MAX);
  const s = baseScale(w, h, viewport) * zoom;
  const mx = Math.max(0, (w * s - viewport) / 2);
  const my = Math.max(0, (h * s - viewport) / 2);
  return { zoom, x: clamp(c.x, -mx, mx) + 0, y: clamp(c.y, -my, my) + 0 }; // + 0: no negative zero
}

/** The square of the source image that the viewport shows, in source pixels. */
export function sourceSquare(c: Crop, w: number, h: number, viewport: number) {
  const s = baseScale(w, h, viewport) * c.zoom;
  const size = viewport / s;
  return { sx: (w * s - viewport) / 2 / s - c.x / s, sy: (h * s - viewport) / 2 / s - c.y / s, size };
}

/** Crop the image to a square JPEG of `AVATAR_PX`, returned as base64 (no metadata: canvas output). */
export function renderAvatar(img: HTMLImageElement, c: Crop, viewport: number): string {
  const w = img.naturalWidth;
  const h = img.naturalHeight;
  const { sx, sy, size } = sourceSquare(clampCrop(c, w, h, viewport), w, h, viewport);
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = AVATAR_PX;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("canvas");
  ctx.fillStyle = "#fff"; // transparent PNGs have no JPEG equivalent
  ctx.fillRect(0, 0, AVATAR_PX, AVATAR_PX);
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(img, sx, sy, size, size, 0, 0, AVATAR_PX, AVATAR_PX);
  return canvas.toDataURL("image/jpeg", 0.88).split(",")[1]!;
}
