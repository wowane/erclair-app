import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { locales } from ".";

// Contract with the API: every error code it can return has copy in every locale (AGENTS.md, language rules),
// unless the UI never shows it to a person.
const NOT_SHOWN: Record<string, string> = {
  unauthenticated: "the client redirects to /login",
  invalid_input: "shown per field (errors.byField)",
  json_required: "CSRF guard: the client always sends JSON",
  invalid_cursor: "cursors come from the API, never from a person",
  storage_backend: "only the scheduled job that deletes expired photos gets it",
};

const API_SRC = fileURLToPath(new URL("../../../api/src/erclair_api", import.meta.url));

function pythonFiles(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) =>
    entry.isDirectory()
      ? pythonFiles(join(dir, entry.name))
      : entry.name.endsWith(".py")
        ? [join(dir, entry.name)]
        : [],
  );
}

function apiErrorCodes(): Set<string> {
  const codes = new Set<string>();
  for (const file of pythonFiles(API_SRC)) {
    const source = readFileSync(file, "utf8");
    for (const m of source.matchAll(/ApiError\(\s*\d{3},\s*"([a-z_]+)"/g)) codes.add(m[1]!);
    for (const m of source.matchAll(/MailError\(\s*"([a-z_]+)"/g)) codes.add(m[1]!); // surfaced by the admin routes
    for (const m of source.matchAll(/jsonify\(error="([a-z_]+)"/g)) codes.add(m[1]!);
  }
  return codes;
}

it("finds the API's error codes", () => {
  expect(apiErrorCodes()).toContain("invalid_credentials"); // the scan itself works
});

describe.each(Object.entries(locales))("%s", (_, messages) => {
  it("has copy for every error code a person can see", () => {
    const missing = [...apiErrorCodes()].filter((code) => !(code in messages.errors.byCode) && !(code in NOT_SHOWN));
    expect(missing).toEqual([]);
  });

  it("does not keep copy for codes the API no longer returns", () => {
    const codes = apiErrorCodes();
    expect(Object.keys(messages.errors.byCode).filter((code) => !codes.has(code))).toEqual([]);
  });
});
