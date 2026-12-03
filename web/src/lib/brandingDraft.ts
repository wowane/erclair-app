/** What the admin is editing on the Customization page, between the saved settings and what is published. */

import type { InstanceSetting, InstanceSettingKey } from "./api/types";
import { type Brand, DEFAULT_NAME, type FooterLink } from "./brand";
import { isHex, legible, type ThemeColors } from "./palette";
import { DEFAULT_THEME, type ThemeChoice, themeOf } from "./themes";

/** `id` only tells rows apart while they are edited. */
export type LinkRow = FooterLink & { id: number };

export type Draft = {
  name: string;
  tagline: string;
  logoName: boolean;
  theme: ThemeChoice;
  /** As picked (they are made legible when shown and saved); `null` until custom colours are first chosen. */
  colors: ThemeColors | null;
  footerText: string;
  links: LinkRow[];
  signature: boolean;
};

function parseLinks(value: string): LinkRow[] {
  try {
    return (JSON.parse(value || "[]") as FooterLink[]).map((l, id) => ({ id, label: l.label, url: l.url }));
  } catch {
    return [];
  }
}

/** The stored form of the custom colours: `#brand #accent #background`. */
function parseColors(value: string): ThemeColors | null {
  const [brand = "", accent = "", background = ""] = value.split(" ");
  return [brand, accent, background].every(isHex) ? { brand, accent, background } : null;
}

const serializeColors = (c: ThemeColors) => {
  const { brand, accent, background } = legible(c);
  return `${brand} ${accent} ${background}`;
};

/** Choosing a theme. The first time custom colours are chosen, they start from the theme worn until then. */
export function pickTheme(draft: Draft, theme: ThemeChoice): Partial<Draft> {
  if (theme !== "custom" || draft.colors) return { theme };
  const { brand, accent, background } = themeOf(draft.theme);
  return { theme, colors: { brand, accent, background } };
}

export function draftOf(settings: InstanceSetting[]): Draft {
  const value = (key: InstanceSettingKey) => settings.find((s) => s.key === key)?.value ?? "";
  const colors = parseColors(value("theme_colors"));
  return {
    name: value("brand_name"),
    tagline: value("brand_tagline"),
    logoName: value("brand_logo_name") !== "false",
    theme: value("theme") === "custom" && colors ? "custom" : themeOf(value("theme")).id,
    colors,
    footerText: value("footer_text"),
    links: parseLinks(value("footer_links")),
    signature: value("footer_signature") !== "false",
  };
}

/** Rows left entirely blank are not links. */
const filled = (links: LinkRow[]) =>
  links.map((l) => ({ label: l.label.trim(), url: l.url.trim() })).filter((l) => l.label || l.url);

/** The setting values a draft stands for; `null` = the built-in default. */
function valuesOf(d: Draft): Partial<Record<InstanceSettingKey, string | null>> {
  const links = filled(d.links);
  return {
    brand_name: d.name.trim() || null,
    brand_tagline: d.tagline.trim() || null,
    brand_logo_name: d.logoName ? null : "false",
    theme: d.theme === DEFAULT_THEME ? null : d.theme,
    // Kept as saved while a preset is worn, so coming back to "custom" finds them again.
    ...(d.theme === "custom" && d.colors ? { theme_colors: serializeColors(d.colors) } : {}),
    footer_text: d.footerText.trim() || null,
    footer_links: links.length ? JSON.stringify(links) : null,
    footer_signature: d.signature ? null : "false",
  };
}

/** Only what differs from the saved state: the body of `PUT /admin/settings`. */
export function changesOf(draft: Draft, saved: Draft): Partial<Record<InstanceSettingKey, string | null>> {
  const before: Record<string, string | null> = valuesOf(saved);
  return Object.fromEntries(Object.entries(valuesOf(draft)).filter(([key, value]) => before[key] !== value));
}

/** The identity the draft would publish, with the pictures already uploaded. Unfinished links are left out. */
export function previewOf(draft: Draft, pictures: Brand): Brand {
  return {
    ...pictures,
    name: draft.name.trim() || DEFAULT_NAME,
    tagline: draft.tagline.trim(),
    theme: draft.theme,
    colors: draft.colors && legible(draft.colors),
    logo_name: draft.logoName,
    footer_text: draft.footerText.trim(),
    footer_links: filled(draft.links).filter((l) => l.label && l.url),
    signature: draft.signature,
  };
}
