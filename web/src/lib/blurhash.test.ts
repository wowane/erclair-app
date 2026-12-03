import { describe, expect, it } from "vitest";

import { decode } from "./blurhash";

// Encoded by the worker (worker/tests/test_blurhash.py): change both or neither.
const SOLID = "L7M}7u^3fQ^3}qoKfQoKfQfQfQfQ"; // RGB (200, 120, 40)
const RED_BLUE = "L~LZ}s|TsRJrsXn~jsa}fQfQfQfQ"; // left half red, right half blue

const pixel = (px: Uint8ClampedArray, width: number, x: number, y: number) =>
  Array.from(px.slice(4 * (x + y * width), 4 * (x + y * width) + 4));

describe("decode", () => {
  it("restores the average color of a solid image", () => {
    // Blurhash keeps the average (DC) exactly; corners drift a little, as in the reference decoder.
    const [w, h] = [32, 24];
    const px = decode(SOLID, w, h)!;
    expect(px).toHaveLength(w * h * 4);
    const avg = [0, 1, 2].map((c) => px.filter((_, i) => i % 4 === c).reduce((a, v) => a + v, 0) / (w * h));
    for (const [c, v] of avg.entries()) expect(Math.abs(v - [200, 120, 40][c]!)).toBeLessThanOrEqual(1);
    expect(pixel(px, w, 16, 12)).toEqual([200, 120, 40, 255]);
  });

  it("keeps the layout of the worker's image", () => {
    const px = decode(RED_BLUE, 32, 32)!;
    const [lr, , lb] = pixel(px, 32, 2, 16);
    const [rr, , rb] = pixel(px, 32, 29, 16);
    expect(lr).toBeGreaterThan(lb! + 100);
    expect(rb).toBeGreaterThan(rr! + 100);
  });

  it.each(["", "L7M}7", SOLID.slice(0, -2), `${SOLID}00`])("rejects malformed %j", (hash) => {
    expect(decode(hash, 4, 4)).toBeNull();
  });
});
