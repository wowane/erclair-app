import { describe, expect, it } from "vitest";

import { fitInside } from "./brandImage";

describe("fitInside", () => {
  it("shrinks to the tighter side, proportions kept", () => {
    expect(fitInside(4000, 1000, 1024, 320)).toEqual({ width: 1024, height: 256 });
    expect(fitInside(1000, 1000, 1024, 320)).toEqual({ width: 320, height: 320 });
  });

  it("enlarges vectors only", () => {
    expect(fitInside(24, 24, 512, 512)).toEqual({ width: 24, height: 24 });
    expect(fitInside(24, 24, 512, 512, true)).toEqual({ width: 512, height: 512 });
  });

  it("never reaches zero", () => {
    expect(fitInside(10000, 1, 1024, 320).height).toBe(1);
  });
});
