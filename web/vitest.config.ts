import { fileURLToPath } from "node:url";

import { defineConfig } from "vitest/config";

// Unit tests for the UI's pure logic (src/**/*.test.ts). End-to-end flows live in e2e/.
export default defineConfig({
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  test: {
    include: ["src/**/*.test.ts"],
    environment: "node",
    restoreMocks: true,
    unstubGlobals: true,
    // Existing tests assert French copy; en.ts is checked by src/i18n/*.test.ts.
    env: { WEB_LOCALE: "fr" },
  },
});
