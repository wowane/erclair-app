"use client";

import { t } from "@/i18n";

/** Error from the Flask API. `message` is already localized from `code` / `field`. */
export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public field?: string,
  ) {
    super(message);
  }
}

function localize(code: string, field: string | undefined, fallback: string | undefined): string {
  if (code === "invalid_input" && field && t.errors.byField[field]) return t.errors.byField[field];
  return t.errors.byCode[code] ?? fallback ?? t.errors.generic;
}

/** What to show for a failed call: the API's message (already localized), else `fallback`. */
export function messageOf(err: unknown, fallback: string = t.errors.unexpected): string {
  return err instanceof ApiError ? err.message : fallback;
}

/** A failed call as a message and, when the API names it, the form field it is about. */
export type Failure = { message: string; field?: string };

export function failureOf(err: unknown): Failure {
  return err instanceof ApiError ? { message: err.message, field: err.field } : { message: t.errors.unexpected };
}

/** Browser → Next.js `/api/*` rewrite → Flask. */
export async function call<T = unknown>(
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE",
  path: string,
  body?: unknown,
): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method,
      headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      credentials: "same-origin",
    });
  } catch {
    throw new ApiError(0, "network", t.errors.network);
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    // Guests of a shared album have no session: their 401s are a password to enter, not a login. The same goes for
    // a wrong password or second-step answer: the form shows it.
    const answersForm = path === "/auth/login" || path.startsWith("/auth/mfa/") || path.startsWith("/public/");
    if (res.status === 401 && !answersForm) window.location.href = "/login";
    const code = data.error ?? "error";
    throw new ApiError(res.status, code, localize(code, data.field, data.message), data.field);
  }
  return data as T;
}

export async function copyText(text: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    // http:// on a LAN IP has no clipboard API: fall back to a hidden textarea.
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    ta.remove();
  }
}
