import { perLocale, t } from "@/i18n";

// Formatters are built per language on first use: the language can change while the server runs.
const rtf = perLocale((l) => new Intl.RelativeTimeFormat(l, { numeric: "auto" }));
const dtf = perLocale((l) => new Intl.DateTimeFormat(l, { dateStyle: "medium", timeStyle: "short" }));

export const num = (n: number) => n.toLocaleString(t.intl);

export function bytes(n: number | undefined | null): string {
  if (!n) return `0 ${t.units[0]}`;
  const i = Math.min(Math.floor(Math.log(n) / Math.log(1024)), t.units.length - 1);
  const v = n / 1024 ** i;
  return `${v.toLocaleString(t.intl, { maximumFractionDigits: v < 10 && i > 0 ? 1 : 0 })} ${t.units[i]}`;
}

export function ago(iso: string | null | undefined, now = Date.now()): string {
  if (!iso) return t.time.never;
  const s = Math.round((new Date(iso).getTime() - now) / 1000);
  const abs = Math.abs(s);
  if (abs < 45) return t.time.justNow;
  if (abs < 3600) return rtf().format(Math.round(s / 60), "minute");
  if (abs < 86400) return rtf().format(Math.round(s / 3600), "hour");
  if (abs < 86400 * 30) return rtf().format(Math.round(s / 86400), "day");
  return dtf().format(new Date(iso));
}

export function date(iso: string | null | undefined): string {
  return iso ? dtf().format(new Date(iso)) : "—";
}

export function initials(name: string): string {
  return name
    .split(/[\s-]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]!.toUpperCase())
    .join("");
}

export function plural(n: number, [one, many]: string[]): string {
  return `${num(n)} ${n > 1 ? many : one}`;
}

export const FORMAT_LABEL = { jpeg: "JPEG", raw: "RAW" } as const;

const dec = (n: number, digits = 1) => n.toLocaleString(t.intl, { maximumFractionDigits: digits });

/** Focal length as set on the lens: "35 mm", "4,2 mm" (phones). */
export const focal = (mm: number) => `${dec(mm)} mm`;

/** f-number: "ƒ/2,8". */
export const aperture = (f: number) => `ƒ/${dec(f)}`;

/** Shutter speed the way cameras show it: "1/250 s" below a second, "1/2,5 s" for slow ones, "2 s" above. */
export function shutter(seconds: number): string {
  if (seconds >= 1) return `${dec(seconds)} s`;
  const d = 1 / seconds;
  return `1/${d >= 10 ? num(Math.round(d)) : dec(d)} s`;
}

const clockFmt = perLocale((l) => new Intl.DateTimeFormat(l, { hour: "2-digit", minute: "2-digit" }));
const clockSecFmt = perLocale(
  (l) => new Intl.DateTimeFormat(l, { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
);
const dayFmt = perLocale((l) => new Intl.DateTimeFormat(l, { weekday: "long", day: "numeric", month: "long" }));
const dayYearFmt = perLocale(
  (l) => new Intl.DateTimeFormat(l, { weekday: "long", day: "numeric", month: "long", year: "numeric" }),
);

/** "14:02", or "14:02:31" with seconds. Local time. */
export function clock(iso: string, seconds = false): string {
  return (seconds ? clockSecFmt : clockFmt)().format(new Date(iso));
}

/** Local calendar day, for grouping: "2026-11-14". */
export function dayKey(iso: string): string {
  const d = new Date(iso);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** "Aujourd'hui", "Hier", "Samedi 14 novembre" (the year only when it is not the current one). */
export function dayLabel(iso: string, now = Date.now()): string {
  const today = new Date(now);
  const yesterday = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 1).toISOString();
  if (dayKey(iso) === dayKey(today.toISOString())) return t.time.today;
  if (dayKey(iso) === dayKey(yesterday)) return t.time.yesterday;
  const d = new Date(iso);
  const label = (d.getFullYear() === today.getFullYear() ? dayFmt : dayYearFmt)().format(d);
  return label.charAt(0).toUpperCase() + label.slice(1);
}

/** "moins d'1 min", "34 min", "4 h 45", "2 h". */
export function duration(ms: number): string {
  const minutes = Math.round(ms / 60000);
  if (minutes < 1) return t.time.underAMinute;
  if (minutes < 60) return `${minutes} min`;
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m ? `${h} h ${String(m).padStart(2, "0")}` : `${h} h`;
}
