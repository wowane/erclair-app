/** Custom colours (white label): the admin picks three, the whole `--p-*` palette of a preset (themes.json) is derived
 *  from them. Pure, and legible by construction: `legible` corrects the picks, the derivation does the rest
 *  (palette.test.ts). The API refuses what `legible` would correct (api/…/instance/themes.py). */

/** The three colours an admin picks, as `#rrggbb`. */
export type ThemeColors = { brand: string; accent: string; background: string };

export const COLOR_KEYS = ["brand", "accent", "background"] as const;

/** White text on the main colour. */
export const MIN_BRAND_CONTRAST = 6;
/** The accent on the main colour (the top bar's current items). */
export const MIN_ACCENT_CONTRAST = 4.5;
/** The page background stays light: at most this contrast with white. */
export const MAX_BACKGROUND_CONTRAST = 1.25;

const WHITE = "#ffffff";
const BLACK = "#000000";

export const isHex = (value: string) => /^#[0-9a-f]{6}$/i.test(value);

const channels = (color: string) => [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16));

/** `share` of `other` mixed into `color`. */
export function mix(color: string, other: string, share: number): string {
  const to = channels(other);
  const mixed = channels(color).map((c, i) => Math.round(c + (to[i]! - c) * share));
  return `#${mixed.map((c) => c.toString(16).padStart(2, "0")).join("")}`;
}

/** WCAG contrast ratio of two colours. */
export function contrast(a: string, b: string): number {
  const luminance = (color: string) => {
    const [r, g, bl] = channels(color).map((v) => {
      const c = v / 255;
      return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r! + 0.7152 * g! + 0.0722 * bl!;
  };
  const [high, low] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (high! + 0.05) / (low! + 0.05);
}

/** `color`, moved towards `target` only as far as `fits` asks. */
function towards(color: string, target: string, fits: (c: string) => boolean): string {
  for (let step = 0; step < 100; step++) {
    const candidate = mix(color, target, step / 100);
    if (fits(candidate)) return candidate;
  }
  return target;
}

/** The nearest legible colours to the admin's picks (the picks themselves when they are fine). */
export function legible(picked: ThemeColors): ThemeColors {
  const brand = towards(picked.brand.toLowerCase(), BLACK, (c) => contrast(c, WHITE) >= MIN_BRAND_CONTRAST);
  return {
    brand,
    accent: towards(picked.accent.toLowerCase(), WHITE, (c) => contrast(c, brand) >= MIN_ACCENT_CONTRAST),
    background: towards(picked.background.toLowerCase(), WHITE, (c) => contrast(c, WHITE) <= MAX_BACKGROUND_CONTRAST),
  };
}

/** Every `--p-*` colour (without the prefix), from picks made legible first. */
export function derivePalette(picked: ThemeColors): Record<string, string> {
  const { brand, accent, background: bg } = legible(picked);
  const bgSoft = mix(bg, brand, 0.06);
  const ink = towards(mix(brand, BLACK, 0.6), BLACK, (c) => contrast(c, bg) >= 10);
  const night = mix(brand, BLACK, 0.64);
  const nightLine = mix(brand, BLACK, 0.34);
  const nightInk = mix(bg, WHITE, 0.3);
  return {
    bg,
    "bg-soft": bgSoft,
    surface: mix(bg, WHITE, 0.72),
    ink,
    muted: towards(mix(ink, bg, 0.3), ink, (c) => contrast(c, bgSoft) >= 4.6),
    line: mix(bg, brand, 0.14),
    "line-2": mix(bg, brand, 0.25),
    "line-3": mix(bg, brand, 0.5),
    brand,
    "brand-hover": mix(brand, BLACK, 0.14),
    "brand-deep": mix(brand, BLACK, 0.24),
    bar: mix(brand, BLACK, 0.26),
    accent,
    "accent-hover": mix(accent, brand, 0.07),
    "accent-light": mix(accent, WHITE, 0.35),
    live: "#5e8a62",
    "pill-bg": mix(bg, brand, 0.11),
    "wm-acc": mix(brand, WHITE, 0.28),
    night,
    "night-soft": mix(brand, BLACK, 0.52),
    "night-line": nightLine,
    "night-line-3": mix(brand, WHITE, 0.22),
    "night-ink": nightInk,
    "night-muted": towards(mix(nightInk, night, 0.3), nightInk, (c) => contrast(c, night) >= 4.6),
    "night-muted-2": mix(nightInk, night, 0.14),
    "night-pill-ink": towards(mix(brand, WHITE, 0.75), WHITE, (c) => contrast(c, nightLine) >= 4.6),
  };
}
