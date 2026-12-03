import { encode } from "uqr";
import { describe, expect, it } from "vitest";

import { qrPath, qrSvg } from "./qr";

/** Rasterise the path back into modules (it only uses `M x y h w v1 h-w z` runs). */
function modules(d: string, size: number): boolean[][] {
  const grid = Array.from({ length: size }, () => Array<boolean>(size).fill(false));
  for (const m of d.matchAll(/M(\d+) (\d+)h(\d+)v1h-\d+z/g)) {
    const [x, y, w] = [Number(m[1]), Number(m[2]), Number(m[3])];
    for (let i = 0; i < w; i++) grid[y]![x + i] = true;
  }
  return grid;
}

describe("qrPath", () => {
  const url = "https://photos.studio.fr/a/mariage-claire-tom";

  it("draws exactly the encoder's dark modules", () => {
    const { size, d } = qrPath(url);
    const expected = encode(url, { ecc: "Q", border: 2 });
    expect(size).toBe(expected.size);
    expect(modules(d, size)).toEqual(expected.data);
  });

  it("keeps a quiet zone around the finder patterns", () => {
    const { size, d } = qrPath(url);
    const grid = modules(d, size);
    expect(grid[0]!.some(Boolean)).toBe(false);
    expect(grid[2]![2]).toBe(true); // top-left finder starts right after the border
  });

  it("makes a standalone SVG file", () => {
    expect(qrSvg(url)).toMatch(/^<svg xmlns="http:\/\/www.w3.org\/2000\/svg" viewBox="0 0 \d+ \d+"/);
  });
});
