import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { en } from "@/i18n/en";
import { fr } from "@/i18n/fr";

import {
  contrast,
  derivePalette,
  legible,
  MAX_BACKGROUND_CONTRAST,
  MIN_ACCENT_CONTRAST,
  MIN_BRAND_CONTRAST,
} from "./palette";
import { chromeOf, DEFAULT_THEME, paletteStyle, THEMES, themeOf } from "./themes";

const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
const palette = (id: string) => themeOf(id).palette;

/** Text on its background, as the stylesheet pairs them, with the minimum ratio (4.5: body text; 3: large). */
const PAIRS: [string, string, number][] = [
  ["ink", "bg", 7],
  ["ink", "surface", 7],
  ["muted", "bg", 4.5],
  ["muted", "bg-soft", 4.5],
  ["ink", "accent", 4.5],
  ["brand-deep", "pill-bg", 4.5],
  ["accent", "brand", 4.5], // the top bar's current items
  ["night-ink", "night", 7],
  ["night-muted", "night", 4.5],
  ["night-pill-ink", "night-line", 4.5],
  ["accent", "night", 4.5],
];

function expectLegible(p: Record<string, string>, context = "") {
  for (const [text, background, minimum] of PAIRS)
    expect(contrast(p[text]!, p[background]!), `${context} ${text} on ${background}`).toBeGreaterThanOrEqual(minimum);
  for (const background of ["brand", "brand-hover", "brand-deep", "bar"])
    expect(contrast("#ffffff", p[background]!), `${context} white on ${background}`).toBeGreaterThanOrEqual(4.5);
}

describe("themes", () => {
  it("start with the default one", () => {
    expect(THEMES[0].id).toBe(DEFAULT_THEME);
    expect(themeOf("nope").id).toBe(DEFAULT_THEME);
    expect(themeOf("lagoon").id).toBe("lagoon");
  });

  it("define the same colours", () => {
    const keys = Object.keys(palette(DEFAULT_THEME)).sort();
    expect(keys.length).toBeGreaterThan(20);
    for (const { id } of THEMES) {
      expect(Object.keys(palette(id)).sort(), id).toEqual(keys);
      for (const colour of Object.values(palette(id))) expect(colour, id).toMatch(/^#[0-9a-f]{6}$/);
    }
    expect(new Set(THEMES.map((x) => x.id)).size).toBe(THEMES.length);
  });

  it.each(THEMES.map((x) => x.id))("%s stays legible", (id) => expectLegible(palette(id)));

  it("each are legible picks: a custom palette can start from any of them", () => {
    for (const { id, brand, accent, background } of THEMES)
      expect(legible({ brand, accent, background }), id).toEqual({ brand, accent, background });
  });

  it("are named in every language", () => {
    for (const messages of [en, fr])
      expect(Object.keys(messages.branding.theme.names)).toEqual(THEMES.map((x) => x.id));
  });

  it("are copied to the API as they are (`make themes`)", () => {
    expect(read("../../../api/src/erclair_api/instance/themes.json")).toBe(read("./themes.json"));
  });

  it("dress a page with their palette", () => {
    expect(paletteStyle("lagoon", null)).toMatchObject({ "--p-brand": "#064e5c", "--p-bg": "#eef3f3" });
    expect(paletteStyle("custom", null)).toEqual(paletteStyle(DEFAULT_THEME, null));
  });

  it("keep the API's thresholds for custom colours", () => {
    const python = read("../../../api/src/erclair_api/instance/themes.py");
    const threshold = (name: string) => Number(python.match(new RegExp(`^${name} = ([\\d.]+)`, "m"))?.[1]);
    expect(threshold("MIN_BRAND_CONTRAST")).toBe(MIN_BRAND_CONTRAST);
    expect(threshold("MIN_ACCENT_CONTRAST")).toBe(MIN_ACCENT_CONTRAST);
    expect(threshold("MAX_BACKGROUND_CONTRAST")).toBe(MAX_BACKGROUND_CONTRAST);
  });
});

describe("custom colours", () => {
  // Extremes and a spread of everything in between (a fixed sequence: the test is repeatable).
  const spread = Array.from(
    { length: 60 },
    (_, i) => `#${((i * 2654435761) % 0xffffff).toString(16).padStart(6, "0")}`,
  );
  const samples = ["#000000", "#ffffff", "#ff0000", "#00ff00", "#0000ff", "#ffff00", "#808080", ...spread];

  it("give a legible palette whatever is picked", () => {
    samples.forEach((brand, i) => {
      const picked = {
        brand,
        accent: samples[(i * 7 + 3) % samples.length]!,
        background: samples[(i * 11 + 5) % samples.length]!,
      };
      const fixed = legible(picked);
      expect(legible(fixed)).toEqual(fixed); // correcting twice changes nothing
      expect(contrast(fixed.brand, "#ffffff")).toBeGreaterThanOrEqual(MIN_BRAND_CONTRAST);
      expect(contrast(fixed.accent, fixed.brand)).toBeGreaterThanOrEqual(MIN_ACCENT_CONTRAST);
      expect(contrast(fixed.background, "#ffffff")).toBeLessThanOrEqual(MAX_BACKGROUND_CONTRAST);
      expectLegible(derivePalette(picked), Object.values(picked).join(" "));
    });
  });

  it("define every colour a preset defines", () => {
    expect(Object.keys(derivePalette(THEMES[0])).sort()).toEqual(Object.keys(palette(DEFAULT_THEME)).sort());
  });

  it("dress a page when chosen", () => {
    const colors = { brand: "#123456", accent: "#fdebb0", background: "#f4f4f4" };
    expect(paletteStyle("custom", colors)).toMatchObject({ "--p-brand": "#123456", "--p-bg": "#f4f4f4" });
    expect(paletteStyle("lagoon", colors)).toEqual(paletteStyle("lagoon", null));
    expect(chromeOf("custom", colors)).toBe("#123456");
    expect(chromeOf("lagoon", colors)).toBe("#064e5c");
  });
});
