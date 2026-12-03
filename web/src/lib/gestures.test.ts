import { describe, expect, it } from "vitest";

import { addSample, rubber, type Sample, speed } from "./gestures";

describe("speed", () => {
  it("is the signed px/ms over the last 100 ms", () => {
    const samples: Sample[] = [
      [0, 0, 0],
      [950, 100, 0],
      [1000, 150, 0],
    ];
    expect(speed(samples, 1000, 1)).toBe(1); // 50 px in 50 ms: the older reading is out of the window
    expect(speed(samples, 1000, 2)).toBe(0);
  });

  it("is signed by the direction", () => {
    expect(
      speed(
        [
          [0, 100, 0],
          [50, 50, 0],
        ],
        50,
        1,
      ),
    ).toBe(-1);
  });

  it("is 0 without movement in time, or without readings", () => {
    expect(speed([[10, 0, 0]], 10, 1)).toBe(0);
    expect(speed([], 10, 1)).toBe(0);
  });
});

describe("rubber", () => {
  it("follows the finger at first, then less and less", () => {
    expect(rubber(0, 400)).toBe(0);
    expect(rubber(10, 400)).toBeGreaterThan(rubber(20, 400) / 2);
    expect(rubber(1000, 400)).toBeLessThan(200 / 1.5); // never past the asymptote width / 3
    expect(rubber(-50, 400)).toBeCloseTo(-rubber(50, 400));
  });
});

describe("addSample", () => {
  it("keeps the latest readings only", () => {
    const samples: Sample[] = [];
    for (let i = 0; i < 10; i++) addSample(samples, [i, i, i]);
    expect(samples).toHaveLength(6);
    expect(samples[0]?.[0]).toBe(4);
  });
});
