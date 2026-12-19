import { describe, expect, it } from "vitest";

import {
  addSample,
  rubber,
  type Sample,
  SHEET_CLOSE,
  SHEET_FLICK,
  SLOP,
  sheetAway,
  sheetPull,
  speed,
} from "./gestures";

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

describe("sheetPull", () => {
  it("waits until the finger has moved past the slop", () => {
    expect(sheetPull(0, 0)).toBe("undecided");
    expect(sheetPull(0, SLOP - 1)).toBe("undecided");
    expect(sheetPull(SLOP, 0)).toBe("undecided");
    expect(sheetPull(0, -SLOP)).toBe("undecided");
  });

  it("is a pull once the finger goes down, even slightly askew", () => {
    expect(sheetPull(0, SLOP)).toBe("pull");
    expect(sheetPull(-20, 40)).toBe("pull");
  });

  it("leaves scrolling up and sideways swipes alone", () => {
    expect(sheetPull(0, -SLOP - 1)).toBe("other");
    expect(sheetPull(40, 20)).toBe("other");
    expect(sheetPull(-40, 0)).toBe("other");
  });
});

describe("sheetAway", () => {
  it("puts the sheet away past the distance", () => {
    expect(sheetAway(SHEET_CLOSE + 1, 0)).toBe(true);
    expect(sheetAway(SHEET_CLOSE, 0)).toBe(false);
  });

  it("puts it away on a downward flick, however short", () => {
    expect(sheetAway(20, SHEET_FLICK + 0.1)).toBe(true);
    expect(sheetAway(20, SHEET_FLICK)).toBe(false);
    expect(sheetAway(20, -1)).toBe(false); // flicked back up
  });
});
