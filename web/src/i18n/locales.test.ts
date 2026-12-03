import { describe, expect, it } from "vitest";
import { DEFAULT_LOCALE, resolveLocale } from ".";
import { en } from "./en";
import { fr } from "./fr";

/** Every key path of a dictionary, records included (the `Messages` type does not check those). */
function keys(value: unknown, prefix = ""): string[] {
  if (typeof value !== "object" || value === null || Array.isArray(value)) return [prefix];
  return Object.entries(value).flatMap(([k, v]) => keys(v, prefix ? `${prefix}.${k}` : k));
}

describe("resolveLocale", () => {
  it("defaults to English", () => {
    expect(DEFAULT_LOCALE).toBe("en");
    expect(resolveLocale(undefined)).toBe("en");
    expect(resolveLocale("")).toBe("en");
    expect(resolveLocale("de")).toBe("en");
  });

  it("accepts supported locales, ignoring case and spaces", () => {
    expect(resolveLocale("fr")).toBe("fr");
    expect(resolveLocale(" FR ")).toBe("fr");
    expect(resolveLocale("en")).toBe("en");
  });
});

describe("dictionaries", () => {
  it("have the same keys in every locale", () => {
    expect(keys(en).sort()).toEqual(keys(fr).sort());
  });

  it("keep the same number of guide steps and menu path entries", () => {
    expect(en.guide.steps.map((s) => s.path?.length ?? 0)).toEqual(fr.guide.steps.map((s) => s.path?.length ?? 0));
  });

  it("speak English in en.ts", () => {
    expect(en.intl).toMatch(/^en-/);
    expect(en.login.submit).toBe("Sign in");
    expect(en.photos.selected(2)).toBe("2 photos selected");
  });
});
