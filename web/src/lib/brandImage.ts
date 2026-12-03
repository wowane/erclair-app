/** Logos and icon are prepared in the browser: whatever the admin picks (SVG included) is drawn on a canvas and
 *  sent as a PNG of a bounded size. No script nor metadata can survive that, and the API only checks the result. */

export type BrandImage = "logo" | "logo-dark" | "icon";

/** The API's limits (api/…/instance/branding.py). `square`: fitted and centred in a square. */
export const BOXES: Record<BrandImage, { width: number; height: number; square: boolean }> = {
  logo: { width: 1024, height: 320, square: false },
  "logo-dark": { width: 1024, height: 320, square: false },
  icon: { width: 512, height: 512, square: true },
};

/** The size of an image fitted inside a box, its proportions kept. Never enlarged unless `enlarge` (vectors). */
export function fitInside(w: number, h: number, boxW: number, boxH: number, enlarge = false) {
  const ratio = Math.min(boxW / w, boxH / h);
  const scale = enlarge ? ratio : Math.min(1, ratio);
  return { width: Math.max(1, Math.round(w * scale)), height: Math.max(1, Math.round(h * scale)) };
}

function load(file: File): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      resolve(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("unreadable image"));
    };
    img.src = url;
  });
}

/** The file as the base64 of a PNG that fits the slot. */
export async function renderBrandImage(file: File, slot: BrandImage): Promise<string> {
  const img = await load(file);
  const box = BOXES[slot];
  const vector = file.type === "image/svg+xml";
  // An SVG may declare no size at all: take it as square.
  const source = { width: img.naturalWidth || box.height, height: img.naturalHeight || box.height };
  const size = fitInside(source.width, source.height, box.width, box.height, vector);
  const canvas = document.createElement("canvas");
  canvas.width = box.square ? Math.max(size.width, size.height) : size.width;
  canvas.height = box.square ? canvas.width : size.height;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("canvas");
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(img, (canvas.width - size.width) / 2, (canvas.height - size.height) / 2, size.width, size.height);
  return canvas.toDataURL("image/png").split(",")[1]!;
}
