import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { DEFAULT_THEME, paletteStyle } from "@/lib/themes";

import { BOLT_OPACITY, BOLT_PATH } from "./Logo";

const read = (path: string) => readFileSync(new URL(path, import.meta.url), "utf8");
/** The stylesheet: every file `app/globals.css` imports, in order. */
const css = [...read("../../app/globals.css").matchAll(/@import "([^"]+)"/g)]
  .map(([, file]) => read(`../../app/${file}`))
  .join("\n");

/** Custom properties declared in every rule of the stylesheet, with the rule's selector. */
function rules(): { selector: string; vars: Record<string, string> }[] {
  return [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)].map(([, selector, body]) => ({
    selector: selector.replace(/\/\*[\s\S]*?\*\//g, "").trim(),
    vars: Object.fromEntries([...body.matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)].map(([, k, v]) => [k, v.trim()])),
  }));
}

/** What the root element holds: the default theme's palette (set by the layout), then what `:root` declares. */
const root = Object.assign(
  paletteStyle(DEFAULT_THEME, null),
  ...rules()
    .filter((r) => r.selector.split(/,\s*/).includes(":root"))
    .reverse() // the first block wins: later ones are the fallbacks inside media queries
    .map((r) => r.vars),
) as Record<string, string>;

function hex(value: string): string {
  const ref = value.match(/^var\((--[\w-]+)\)$/);
  return ref ? hex(root[ref[1]]) : value;
}

/** WCAG relative luminance of a #rrggbb colour. */
function luminance(color: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(color.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

describe("wordmark", () => {
  const themed = rules().filter((r) => "--wm-ink" in r.vars || "--wm-acc" in r.vars);

  it("is themed in several places, always both halves together", () => {
    expect(themed.length).toBeGreaterThanOrEqual(3);
    for (const r of themed)
      expect(Object.keys(r.vars), r.selector).toEqual(expect.arrayContaining(["--wm-ink", "--wm-acc"]));
  });

  it('keeps "clair" lighter than "er" on every surface', () => {
    for (const r of themed) {
      const er = luminance(hex(r.vars["--wm-ink"]));
      const clair = luminance(hex(r.vars["--wm-acc"]));
      expect((clair + 0.05) / (er + 0.05), r.selector).toBeGreaterThanOrEqual(1.25);
    }
  });
});

describe("symbol", () => {
  it("draws the same bolt in the static icons and diagrams", () => {
    for (const file of [
      "../../../public/icon.svg",
      "../../../../docs/assets/icon.svg",
      "../../../../docs/how-it-works.svg",
      "../../../../docs/architecture.svg",
    ]) {
      expect(read(file), file).toMatch(new RegExp(`d="${BOLT_PATH}" fill="#[0-9A-Fa-f]{6}" opacity="${BOLT_OPACITY}"`));
    }
  });
});
