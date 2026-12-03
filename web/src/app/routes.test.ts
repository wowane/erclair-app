import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import { expect, it } from "vitest";

// The language can change while the server runs, and Next renders a page in parallel with its layouts:
// every route file must wait for it with `withLocale` (i18n/server.ts), or a page may render in the old language.
const APP = fileURLToPath(new URL(".", import.meta.url));
const ROUTE_FILES = new Set(["page.tsx", "layout.tsx", "not-found.tsx"]);

function routeFiles(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) =>
    entry.isDirectory()
      ? routeFiles(join(dir, entry.name))
      : ROUTE_FILES.has(entry.name)
        ? [join(dir, entry.name)]
        : [],
  );
}

it("finds the route files", () => {
  expect(routeFiles(APP).length).toBeGreaterThan(10);
});

it("wraps every page, layout and not-found in withLocale", () => {
  const missing = routeFiles(APP).filter((f) => !/^export default withLocale\(\w+\);$/m.test(readFileSync(f, "utf8")));
  expect(missing.map((f) => f.slice(APP.length))).toEqual([]);
});
