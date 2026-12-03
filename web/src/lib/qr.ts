import { encode } from "uqr";

/** QR code as one SVG path in module units (`size` × `size`), quiet zone included.
 *  ECC "Q" survives a smudged print or a phone screen glare. */
export function qrPath(text: string): { size: number; d: string } {
  const qr = encode(text, { ecc: "Q", border: 2 });
  let d = "";
  qr.data.forEach((row, y) => {
    let x = 0;
    while (x < row.length) {
      if (!row[x]) {
        x++;
        continue;
      }
      const start = x;
      while (x < row.length && row[x]) x++;
      d += `M${start} ${y}h${x - start}v1h${start - x}z`; // one run of dark modules
    }
  });
  return { size: qr.size, d };
}

/** Standalone SVG file (prints sharp at any size). */
export function qrSvg(text: string, dark = "#18241a", light = "#ffffff"): string {
  const { size, d } = qrPath(text);
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${size} ${size}" shape-rendering="crispEdges"><rect width="${size}" height="${size}" fill="${light}"/><path fill="${dark}" d="${d}"/></svg>`;
}

/** Save the QR code as a PNG (1200 px: crisp on a printed table card or a slide). */
export async function downloadQrPng(text: string, filename: string, px = 1200): Promise<void> {
  const svg = new Blob([qrSvg(text)], { type: "image/svg+xml" });
  const url = URL.createObjectURL(svg);
  try {
    const img = new Image();
    img.src = url;
    await img.decode();
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = px;
    const ctx = canvas.getContext("2d")!;
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(img, 0, 0, px, px);
    const png = await new Promise<Blob>((resolve, reject) =>
      canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("toBlob"))), "image/png"),
    );
    const a = document.createElement("a");
    a.href = URL.createObjectURL(png);
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  } finally {
    URL.revokeObjectURL(url);
  }
}
