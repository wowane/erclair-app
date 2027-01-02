import "server-only";

import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { cache } from "react";
import type { User } from "./types";
import { API_URL } from "./url";

/** One call from a server component to Flask (not through the rewrite): never cached, the session cookie
 *  forwarded unless the endpoint is public. */
async function fetchApi(path: string, { cookie = true }: { cookie?: boolean } = {}): Promise<Response> {
  const headers = cookie ? { cookie: (await cookies()).toString() } : undefined;
  return fetch(`${API_URL}/api${path}`, { headers, cache: "no-store" });
}

async function body<T>(res: Response, path: string): Promise<T> {
  if (!res.ok) throw new Error(`API ${path} → ${res.status}`);
  return res.json() as Promise<T>;
}

export async function api<T>(path: string): Promise<T> {
  const res = await fetchApi(path);
  if (res.status === 401) redirect("/login");
  if (res.status === 403) {
    // A deployment that requires a second factor sends accounts without one to set it up (the only page they can use).
    const { error } = (await res.json().catch(() => ({}))) as { error?: string };
    redirect(error === "mfa_setup_required" ? "/account" : "/");
  }
  if (res.status === 404) notFound();
  return body<T>(res, path);
}

/** Current user, memoised per request. */
export const getMe = cache(async () => {
  const { user, ...session } = await api<{ user: User; mfa_setup_required: boolean; api_version: string }>("/auth/me");
  return { ...user, ...session };
});

/** Shared-album endpoints for guests: no login, cookies forwarded (album password unlock).
 *  `null` means locked (password changed since the page asked): show the password form. */
export async function publicApi<T>(path: string): Promise<T | null> {
  const res = await fetchApi(`/public${path}`);
  if (res.status === 404) notFound();
  if (res.status === 401) return null;
  return body<T>(res, `/public${path}`);
}

/** The invitation behind a sign-up link, or `null` when the link is not valid (unknown, expired, used or revoked:
 *  the API answers the same 404 for all of them). */
export async function invitationPreview(token: string): Promise<{ email: string; name: string | null } | null> {
  const path = `/public/invitations/${encodeURIComponent(token)}`;
  const res = await fetchApi(path, { cookie: false });
  if (res.status === 404) return null;
  return body(res, path);
}

/** The address behind an open sign-up link, or `null` when the link is not valid (unknown, expired or used, or sign-up
 *  turned off since: one 404 for all). */
export async function signupPreview(token: string): Promise<{ email: string } | null> {
  const path = `/public/signup/${encodeURIComponent(token)}`;
  const res = await fetchApi(path, { cookie: false });
  if (res.status === 404) return null;
  return body(res, path);
}

/** The address waiting behind a confirmation link, or `null` when the link is not valid (one 404 for all). */
export async function emailChangePreview(token: string): Promise<{ email: string } | null> {
  const path = `/public/email-change/${encodeURIComponent(token)}`;
  const res = await fetchApi(path, { cookie: false });
  if (res.status === 404) return null;
  return body(res, path);
}

/** Whether this instance can e-mail a password reset link (`false` too when the API does not answer). */
export async function passwordResetAvailable(): Promise<boolean> {
  try {
    const res = await fetchApi("/public/instance", { cookie: false });
    return res.ok && Boolean(((await res.json()) as { password_reset?: boolean }).password_reset);
  } catch {
    return false;
  }
}

/** Whether a password reset link is still usable. Unknown, expired, used and closed links all answer 404. */
export async function passwordResetValid(token: string): Promise<boolean> {
  const path = `/public/password-reset/${encodeURIComponent(token)}`;
  const res = await fetchApi(path, { cookie: false });
  if (res.status === 404) return false;
  await body(res, path);
  return true;
}
