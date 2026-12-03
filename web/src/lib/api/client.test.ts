import { afterEach, describe, expect, it, vi } from "vitest";

import { fr } from "@/i18n/fr";

import { ApiError, call } from "./client";

function reply(status: number, body?: unknown) {
  return vi.fn().mockResolvedValue(
    new Response(body === undefined ? "" : JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    }),
  );
}

async function failure(promise: Promise<unknown>): Promise<ApiError> {
  const error = await promise.catch((e: unknown) => e);
  expect(error).toBeInstanceOf(ApiError);
  return error as ApiError;
}

afterEach(() => vi.unstubAllGlobals());

describe("call", () => {
  it("sends JSON through the /api rewrite with the session cookie", async () => {
    const fetch = reply(200, { ok: true });
    vi.stubGlobal("fetch", fetch);
    await expect(call("POST", "/me/albums", { name: "Gala" })).resolves.toEqual({ ok: true });
    expect(fetch).toHaveBeenCalledWith("/api/me/albums", {
      method: "POST",
      headers: { "Content-Type": "application/json" }, // CSRF guard: writes must be JSON
      body: '{"name":"Gala"}',
      credentials: "same-origin",
    });
  });

  it("sends no body nor content type on reads", async () => {
    const fetch = reply(200, {});
    vi.stubGlobal("fetch", fetch);
    await call("GET", "/me/space");
    expect(fetch.mock.calls[0]![1]).toMatchObject({ headers: undefined, body: undefined });
  });

  it("shows French copy for known error codes", async () => {
    vi.stubGlobal(
      "fetch",
      reply(409, { error: "email_taken", message: "An account already uses this email.", field: "email" }),
    );
    const e = await failure(call("POST", "/admin/users", {}));
    expect([e.status, e.code, e.field, e.message]).toEqual([409, "email_taken", "email", fr.errors.byCode.email_taken]);
  });

  it("shows French copy per field for validation errors", async () => {
    vi.stubGlobal(
      "fetch",
      reply(400, {
        error: "invalid_input",
        message: "String should have at least 10 characters",
        field: "new_password",
      }),
    );
    expect((await failure(call("POST", "/auth/password", {}))).message).toBe(fr.errors.byField.new_password);
  });

  it("falls back to the API message, then to a generic one", async () => {
    vi.stubGlobal("fetch", reply(418, { error: "teapot", message: "I'm a teapot." }));
    expect((await failure(call("GET", "/x"))).message).toBe("I'm a teapot.");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("<html>Bad gateway</html>", { status: 502 })));
    const e = await failure(call("GET", "/x"));
    expect([e.code, e.message]).toEqual(["error", fr.errors.generic]);
  });

  it("reports network failures", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    const e = await failure(call("GET", "/me/space"));
    expect([e.status, e.code, e.message]).toEqual([0, "network", fr.errors.network]);
  });

  it("sends an expired session back to the login page", async () => {
    const location = { href: "/space" };
    vi.stubGlobal("window", { location });
    vi.stubGlobal("fetch", reply(401, { error: "unauthenticated", message: "Authentication required." }));
    await failure(call("GET", "/me/space"));
    expect(location.href).toBe("/login");
  });

  it("does not redirect when a second-step answer is wrong", async () => {
    const location = { href: "/login" };
    vi.stubGlobal("window", { location });
    vi.stubGlobal("fetch", reply(401, { error: "invalid_mfa_code", message: "That code is not right." }));
    const e = await failure(call("POST", "/auth/mfa/verify", {}));
    expect(e.message).toBe(fr.errors.byCode.invalid_mfa_code);
    expect(location.href).toBe("/login");
  });

  it("does not redirect when the login itself fails", async () => {
    const location = { href: "/login" };
    vi.stubGlobal("window", { location });
    vi.stubGlobal("fetch", reply(401, { error: "invalid_credentials", message: "Incorrect email or password." }));
    const e = await failure(call("POST", "/auth/login", {}));
    expect(e.message).toBe(fr.errors.byCode.invalid_credentials);
    expect(location.href).toBe("/login");
  });
});
