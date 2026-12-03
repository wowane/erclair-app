/** What the instance calls itself and looks like (white label), as the API publishes it
 *  (`/api/public/instance`, api/…/instance/brand.py). */

import type { ThemeColors } from "./palette";
import { DEFAULT_THEME, type ThemeChoice, themeOf } from "./themes";

export const DEFAULT_NAME = "erclair";
export const MAX_FOOTER_LINKS = 5;

export type FooterLink = { label: string; url: string };

export type Brand = {
  name: string;
  /** Empty: the built-in one, in the instance's language. */
  tagline: string;
  theme: ThemeChoice;
  /** The admin's own colours, worn when the theme is `custom`. */
  colors: ThemeColors | null;
  footer_text: string;
  footer_links: FooterLink[];
  /** The "erclair" logo and link at the foot of pages and e-mails. */
  signature: boolean;
  /** Write the name beside an uploaded logo. */
  logo_name: boolean;
  logo: string | null;
  logo_dark: string | null;
  icon: string | null;
};

export const DEFAULT_BRAND: Brand = {
  name: DEFAULT_NAME,
  tagline: "",
  theme: DEFAULT_THEME,
  colors: null,
  footer_text: "",
  footer_links: [],
  signature: true,
  logo_name: true,
  logo: null,
  logo_dark: null,
  icon: null,
};

/** The published identity over the defaults: an API that does not answer leaves erclair's own. */
export function resolveBrand(raw: Partial<Brand> | null | undefined): Brand {
  const brand = { ...DEFAULT_BRAND, ...raw };
  const theme = brand.theme === "custom" && brand.colors ? "custom" : themeOf(brand.theme).id;
  return { ...brand, name: brand.name || DEFAULT_NAME, theme };
}

/** The picture that stands for the instance beside its name, on a light or a dark surface: the logo, else the
 *  icon, else `null` (the built-in symbol). `named`: whether the name is written next to it. */
export function lockupOf(brand: Brand, dark: boolean): { src: string | null; named: boolean; wide: boolean } {
  const logo = (dark ? brand.logo_dark : null) ?? brand.logo;
  if (logo) return { src: logo, named: brand.logo_name, wide: true };
  return { src: brand.icon, named: true, wide: false };
}

/** A file name made from the instance's name (downloads). */
export const fileSlug = (name: string) =>
  name
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "") || "gallery";
