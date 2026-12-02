import { t } from "@/i18n";

/** Shared albums live at `/a/<slug>`: short enough to type from a printed card. */
export const sharePath = (slug: string) => `/a/${slug}`;

export const shareUrl = (origin: string, slug: string) => `${origin}${sharePath(slug)}`;

/** The address without its scheme, as people read it aloud: `photos.studio.fr/a/mariage-claire`. */
export const displayUrl = (url: string) => url.replace(/^https?:\/\//, "");

/** Live clean-up of a typed address, matching the API's rules (lowercase ASCII, digits, single hyphens). */
export function slugInput(value: string): string {
  return value
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+/, "")
    .slice(0, 60);
}

/** "17 novembre 2026", or "du 16 au 17 novembre 2026" when the photos span several days. */
export function dayRange(first: string | null | undefined, last: string | null | undefined): string | null {
  if (!first || !last) return null;
  const long = new Intl.DateTimeFormat(t.intl, { day: "numeric", month: "long", year: "numeric" });
  const a = new Date(first);
  const b = new Date(last);
  if (long.format(a) === long.format(b)) return long.format(a);
  // formatRange drops what both ends share ("16–17 novembre 2026").
  return long.formatRange(a, b);
}

/** Viewer caption for guests: the capture time, which means more to them than a file name. */
export function shotAt(iso: string | null | undefined): string {
  if (!iso) return "";
  return new Intl.DateTimeFormat(t.intl, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }).format(
    new Date(iso),
  );
}
