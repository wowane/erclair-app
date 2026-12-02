import { describe, expect, it } from "vitest";

import { baseScale, clampCrop, sourceSquare, ZOOM_MAX } from "./avatar";

const V = 200;

describe("baseScale", () => {
  it("covers the viewport with the short side", () => {
    expect(baseScale(4000, 2000, V)).toBe(0.1);
    expect(baseScale(1000, 3000, V)).toBe(0.2);
  });
});

describe("clampCrop", () => {
  it("keeps zoom within 1..max", () => {
    expect(clampCrop({ zoom: 0.2, x: 0, y: 0 }, 400, 400, V).zoom).toBe(1);
    expect(clampCrop({ zoom: 99, x: 0, y: 0 }, 400, 400, V).zoom).toBe(ZOOM_MAX);
  });

  it("does not let a square image move at zoom 1", () => {
    expect(clampCrop({ zoom: 1, x: 50, y: -50 }, 400, 400, V)).toEqual({ zoom: 1, x: 0, y: 0 });
  });

  it("lets a landscape image slide sideways only up to its edge", () => {
    // 400x200 at scale 1: 400 px wide on a 200 px viewport -> 100 px of play each way.
    expect(clampCrop({ zoom: 1, x: 500, y: 40 }, 400, 200, V)).toEqual({ zoom: 1, x: 100, y: 0 });
    expect(clampCrop({ zoom: 1, x: -500, y: 0 }, 400, 200, V).x).toBe(-100);
  });

  it("widens the play when zooming in", () => {
    expect(clampCrop({ zoom: 2, x: 999, y: 999 }, 400, 400, V)).toEqual({ zoom: 2, x: 100, y: 100 });
  });
});

describe("sourceSquare", () => {
  it("is the centred short-side square at zoom 1", () => {
    expect(sourceSquare({ zoom: 1, x: 0, y: 0 }, 400, 200, V)).toEqual({ sx: 100, sy: 0, size: 200 });
  });

  it("halves at zoom 2, still centred", () => {
    expect(sourceSquare({ zoom: 2, x: 0, y: 0 }, 400, 200, V)).toEqual({ sx: 150, sy: 50, size: 100 });
  });

  it("follows a drag: moving the image right shows more of its left", () => {
    expect(sourceSquare({ zoom: 1, x: 100, y: 0 }, 400, 200, V).sx).toBe(0);
    expect(sourceSquare({ zoom: 1, x: -100, y: 0 }, 400, 200, V).sx).toBe(200);
  });
});
