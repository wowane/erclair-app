/** Mosaic of the space's live wall: 11 tiles that fill a 6 x 3 grid exactly (`grid-auto-flow: dense`).
 *  The newest photo is the big tile; the others are listed newest first. */
export type WallTile = { cols: number; rows: number };

const PATTERN: readonly WallTile[] = [
  { cols: 2, rows: 2 },
  { cols: 1, rows: 1 },
  { cols: 1, rows: 2 },
  { cols: 1, rows: 1 },
  { cols: 1, rows: 1 },
  { cols: 2, rows: 1 },
  { cols: 1, rows: 1 },
  { cols: 2, rows: 1 },
  { cols: 1, rows: 1 },
  { cols: 1, rows: 1 },
  { cols: 2, rows: 1 },
];

/** How many photos the wall shows (the API's `photos.recent` carries as many). */
export const WALL_SIZE = PATTERN.length;
export const WALL_COLUMNS = 6;
export const WALL_ROWS = 3;

export function wallTile(index: number): WallTile {
  return PATTERN[index % PATTERN.length]!;
}
