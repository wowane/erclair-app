import { describe, expect, it } from "vitest";

import { appVersion, DEFAULT_API_URL, webInfo } from "./system";

describe("webInfo", () => {
  it("reports the version, runtime and variables, flagging defaults", () => {
    const info = webInfo({ APP_VERSION: "main-70a31bb", NODE_ENV: "production", WEB_LOCALE: "fr" }, "v24.1.0");
    expect(info.version).toBe("main-70a31bb");
    const byName = Object.fromEntries(info.config.map((e) => [e.name, e]));
    expect(byName["Node.js"].value).toBe("24.1.0");
    expect(byName["Next.js"].value).toMatch(/^\d+\.\d+\.\d+/);
    expect(byName.NODE_ENV).toMatchObject({ value: "production", default: false });
    expect(byName.WEB_LOCALE).toMatchObject({ value: "fr", default: false }); // vitest.config.ts
    expect(byName.WEB_API_URL).toMatchObject({ value: DEFAULT_API_URL, default: true });
    expect(info.config.every((e) => !e.secret)).toBe(true);
  });

  it("flags the language as default when WEB_LOCALE is unset (the admin can then change it)", () => {
    const byName = Object.fromEntries(webInfo({}, "v24.1.0").config.map((e) => [e.name, e]));
    expect(byName.WEB_LOCALE).toMatchObject({ default: true });
  });

  it("falls back to dev without APP_VERSION", () => {
    expect(appVersion({})).toBe("dev");
  });
});
