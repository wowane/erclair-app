import "server-only";

import type { Metadata } from "next";
import { cache } from "react";

import { API_URL } from "@/lib/api/url";
import type { Brand } from "@/lib/brand";

import { resolveLocale } from ".";

/** The public `/api/public/instance` (no session needed), fetched once per request. `null` if the API does not answer. */
type PublicInstance = { locale?: string; signup?: boolean; analytics_script?: string; brand?: Brand };

export const publicInstance = cache(async (): Promise<PublicInstance | null> => {
  try {
    const res = await fetch(`${API_URL}/api/public/instance`, { cache: "no-store", signal: AbortSignal.timeout(3000) });
    return res.ok ? await res.json() : null;
  } catch {
    return null;
  }
});

/**
 * Settles the language of this request: `WEB_LOCALE` when set, otherwise the one the administrator saved
 * (public `/api/public/instance`, no session needed so the login page speaks it too). Memoised per
 * request. If the API does not answer, the last known language stays.
 *
 * Call it before anything reads `t`: root layout and every `generateMetadata`.
 */
export const syncLocale = cache(async (): Promise<void> => {
  const fromEnv = process.env.WEB_LOCALE?.trim();
  if (fromEnv) {
    globalThis.__WEB_LOCALE__ = resolveLocale(fromEnv);
    return;
  }
  const instance = await publicInstance();
  // no answer: keep the previous language, the pages that need the API will report it themselves
  if (instance) globalThis.__WEB_LOCALE__ = resolveLocale(instance.locale);
});

/**
 * Wraps a page, layout or not-found component so it renders in this request's language. Next renders a page
 * in parallel with its layouts, so nobody else can promise the language is settled by then: every file in
 * `app/` that renders copy goes through it (`routes.test.ts` checks).
 */
export function withLocale<A extends unknown[], R>(component: (...args: A) => R): (...args: A) => Promise<Awaited<R>> {
  return async (...args: A): Promise<Awaited<R>> => {
    await syncLocale();
    return await component(...args);
  };
}

/** `generateMetadata` for a page whose title is a message: `export const generateMetadata = pageTitle(() => t.x.title)`. */
export const pageTitle = (title: () => string) => async (): Promise<Metadata> => {
  await syncLocale();
  return { title: title() };
};
