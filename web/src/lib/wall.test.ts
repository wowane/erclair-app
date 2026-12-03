import { describe, expect, it } from "vitest";

import { WALL_COLUMNS, WALL_ROWS, WALL_SIZE, wallTile } from "./wall";

describe("wallTile", () => {
  it("makes the newest photo the big tile", () => {
    expect(wallTile(0)).toEqual({ cols: 2, rows: 2 });
  });

  it("fills the grid exactly, so a full wall has no hole", () => {
    let cells = 0;
    for (let i = 0; i < WALL_SIZE; i++) {
      const { cols, rows } = wallTile(i);
      expect(cols).toBeLessThanOrEqual(WALL_COLUMNS);
      expect(rows).toBeLessThanOrEqual(WALL_ROWS);
      cells += cols * rows;
    }
    expect(cells).toBe(WALL_COLUMNS * WALL_ROWS);
  });

  it("repeats its pattern for longer lists", () => {
    expect(wallTile(WALL_SIZE)).toEqual(wallTile(0));
  });
});
