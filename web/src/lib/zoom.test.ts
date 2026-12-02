import { describe, expect, it } from "vitest";

import { clampPan, elastic, FIT, type Frame, isZoomed, maxScale, quickScale, settle, zoomAt } from "./zoom";

// A 400 x 300 photo in the middle of a 400 x 600 stage: black bands above and below.
const frame: Frame = { photo: { w: 400, h: 300 }, stage: { w: 400, h: 600 }, dx: 0, dy: 0 };

describe("scales", () => {
  it("reaches the actual pixels on a click, and twice that at most", () => {
    expect(quickScale(6000, 400, 2)).toBe(7.5);
    expect(maxScale(6000, 400, 2)).toBe(12); // capped
    expect(maxScale(4000, 400, 2)).toBe(10);
  });

  it("still zooms into a small preview", () => {
    expect(quickScale(1600, 1200, 2)).toBe(2.5);
    expect(maxScale(1600, 1200, 2)).toBe(4);
  });

  it("survives a photo not laid out yet", () => {
    expect(quickScale(6000, 0, 2)).toBe(2.5);
  });
});

describe("zoomAt", () => {
  it("keeps the point under the pointer", () => {
    const v = zoomAt({ scale: 2, x: 10, y: -20 }, 5, 100, 50);
    // The photo point under (100, 50) before and after.
    expect((100 - v.x) / v.scale).toBeCloseTo((100 - 10) / 2);
    expect((50 - v.y) / v.scale).toBeCloseTo((50 + 20) / 2);
  });
});

describe("clampPan", () => {
  it("never lets an edge come inside the stage", () => {
    expect(clampPan({ scale: 3, x: 1000, y: -1000 }, frame)).toEqual({ scale: 3, x: 400, y: -150 });
  });

  it("keeps an axis that still fits where it is", () => {
    expect(clampPan({ scale: 1.5, x: 0, y: 80 }, frame).y).toBe(0);
  });

  it("accounts for a photo off the stage's centre", () => {
    expect(clampPan({ scale: 3, x: 1000, y: -1000 }, { ...frame, dy: -4 })).toEqual({ scale: 3, x: 400, y: -146 });
  });
});

describe("settle", () => {
  it("goes back to fit below it", () => {
    expect(settle({ scale: 0.6, x: 30, y: 30 }, frame, 8)).toEqual(FIT);
    expect(isZoomed(FIT)).toBe(false);
  });

  it("comes back to the maximum around the gesture", () => {
    expect(settle({ scale: 16, x: 0, y: 0 }, frame, 8, 100, 0)).toEqual({ scale: 8, x: 50, y: 0 });
  });
});

describe("elastic", () => {
  it("follows freely within the limits", () => {
    const v = { scale: 3, x: 100, y: 50 };
    expect(elastic(v, frame, 8)).toEqual(v);
  });

  it("resists past them", () => {
    const v = elastic({ scale: 3, x: 500, y: 0 }, frame, 8);
    expect(v.x).toBeCloseTo(435);
    expect(elastic({ scale: 16, x: 0, y: 0 }, frame, 8).scale).toBeLessThan(11);
    expect(elastic({ scale: 0.5, x: 0, y: 0 }, frame, 8).scale).toBeGreaterThan(0.5);
  });
});
