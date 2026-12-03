import { en } from "./en";
import { fr, type Messages } from "./fr";

export type { Messages };

/** Every UI language. Adding one = a dictionary implementing `Messages`, registered here. */
export const locales = { en, fr } satisfies Record<string, Messages>;

export type Locale = keyof typeof locales;

export const DEFAULT_LOCALE: Locale = "en";

/** Raw locale value (`WEB_LOCALE`, or the language saved in the admin) -> supported locale, falling back to English for empty or unknown values. */
export function resolveLocale(value: string | undefined): Locale {
  const v = value?.trim().toLowerCase();
  return v && v in locales ? (v as Locale) : DEFAULT_LOCALE;
}

declare global {
  // The language in use, shared by every module instance of the process (Next bundles server
  // components and their server-side render separately) and by the browser: see `getLocale`.
  var __WEB_LOCALE__: string | undefined;
}

/** Name of the global the server sets per request (`syncLocale`) and the root layout copies to the browser. */
const GLOBAL = "__WEB_LOCALE__";

/**
 * UI language, `WEB_LOCALE` when set, otherwise the one the administrator saved (en | fr), read at run
 * time: no rebuild, no restart. The server refreshes it on every request (`syncLocale`, i18n/server.ts) and
 * the root layout hands it to the browser (`localeScript`) before any bundle runs, so server and client
 * components agree. Backends stay English.
 */
export function getLocale(): Locale {
  // In the browser the global is always set by the root layout's script; `process` only exists on the server.
  const raw = globalThis.__WEB_LOCALE__ ?? (typeof process === "undefined" ? undefined : process.env.WEB_LOCALE);
  return resolveLocale(raw);
}

/** Inline script for the document head: exposes the resolved locale to client components. */
export const localeScript = () => `window.${GLOBAL}=${JSON.stringify(getLocale())};`;

/** The messages of the language in use. Resolved on every access, never at import time: do not
 *  destructure it into module-level constants. */
export const t: Messages = new Proxy({} as Messages, {
  get: (_, key) => locales[getLocale()][key as keyof Messages],
  has: (_, key) => key in locales[getLocale()],
  ownKeys: () => Reflect.ownKeys(locales[getLocale()]),
  getOwnPropertyDescriptor: (_, key) => ({
    value: locales[getLocale()][key as keyof Messages],
    enumerable: true,
    configurable: true,
  }),
});

/** A value derived from the messages (an `Intl` formatter, say), built once per language. */
export function perLocale<T>(make: (intl: string) => T): () => T {
  const built = new Map<string, T>();
  return () => {
    const intl = t.intl;
    if (!built.has(intl)) built.set(intl, make(intl));
    return built.get(intl)!;
  };
}
