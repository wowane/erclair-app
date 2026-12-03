/** The colour themes an admin can pick: the presets of `themes.json`, in the order they are offered (the first is the
 *  default), or colours of their own (`custom`, derived by `palette.ts`). `themes.json` is the one place a preset is
 *  written; the API reads a copy of it (`make themes`) for what its e-mails need. A page wears a theme through the
 *  `--p-*` variables (styles/tokens.css builds on them), set on the element by `paletteStyle`. */

import { derivePalette, type ThemeColors } from "./palette";
import PRESETS from "./themes.json";

/** Each preset names its three base colours, for what cannot read a stylesheet variable (the browser's
 *  `theme-color`) and to start a custom palette from it. */
export const THEMES = PRESETS.map(({ id, palette }) => ({
  id,
  brand: palette.brand,
  accent: palette.accent,
  background: palette.bg,
  palette: palette as Record<string, string>,
}));

/** A preset's id. */
export type ThemeId = string;
export type ThemeChoice = ThemeId | "custom";

export const DEFAULT_THEME: ThemeId = THEMES[0]!.id;

/** The preset of that id, else the default one. */
export const themeOf = (id: unknown) => THEMES.find((x) => x.id === id) ?? THEMES[0]!;

/** What an element needs to wear a theme: its `--p-*` variables. */
export function paletteStyle(theme: ThemeChoice, colors: ThemeColors | null): Record<string, string> {
  const palette = theme === "custom" && colors ? derivePalette(colors) : themeOf(theme).palette;
  return Object.fromEntries(Object.entries(palette).map(([k, v]) => [`--p-${k}`, v]));
}

/** The main colour in use. */
export const chromeOf = (theme: ThemeChoice, colors: ThemeColors | null): string =>
  theme === "custom" && colors ? colors.brand : themeOf(theme).brand;
