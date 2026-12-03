import { afterEach, describe, expect, it } from "vitest";
import { getLocale, perLocale, t } from ".";
import { en } from "./en";
import { fr } from "./fr";

afterEach(() => {
  globalThis.__WEB_LOCALE__ = undefined;
});

describe("language at run time", () => {
  it("follows WEB_LOCALE until the server settles another language", () => {
    expect(getLocale()).toBe("fr"); // vitest.config.ts
    expect(t.intl).toBe(fr.intl);
  });

  it("switches without reloading the module", () => {
    globalThis.__WEB_LOCALE__ = "en";
    expect(getLocale()).toBe("en");
    expect(t.login.title).toBe(en.login.title);
    expect(Object.keys(t.errors.byCode)).toEqual(Object.keys(en.errors.byCode));

    globalThis.__WEB_LOCALE__ = "fr";
    expect(t.login.title).toBe(fr.login.title);
  });

  it("ignores an unknown language", () => {
    globalThis.__WEB_LOCALE__ = "de";
    expect(getLocale()).toBe("en");
  });

  it("builds a derived value once per language", () => {
    let built = 0;
    const fmt = perLocale((intl) => {
      built++;
      return intl;
    });
    globalThis.__WEB_LOCALE__ = "en";
    expect([fmt(), fmt()]).toEqual([en.intl, en.intl]);
    globalThis.__WEB_LOCALE__ = "fr";
    expect(fmt()).toBe(fr.intl);
    expect(built).toBe(2);
  });
});
