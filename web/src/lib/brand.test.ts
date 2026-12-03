import { describe, expect, it } from "vitest";

import { DEFAULT_BRAND, fileSlug, lockupOf, resolveBrand } from "./brand";

describe("resolveBrand", () => {
  it("falls back to erclair's identity", () => {
    expect(resolveBrand(null)).toEqual(DEFAULT_BRAND);
    expect(resolveBrand({ name: "", theme: "neon" as never })).toEqual(DEFAULT_BRAND);
  });

  it("keeps what the instance publishes", () => {
    const brand = resolveBrand({ name: "Studio Lumen", theme: "lagoon", signature: false });
    expect(brand).toMatchObject({ name: "Studio Lumen", theme: "lagoon", signature: false, logo_name: true });
  });

  it("wears custom colours only when there are some", () => {
    const colors = { brand: "#123456", accent: "#fdebb0", background: "#f4f4f4" };
    expect(resolveBrand({ theme: "custom", colors }).theme).toBe("custom");
    expect(resolveBrand({ theme: "custom" }).theme).toBe("sage");
  });
});

describe("lockupOf", () => {
  it("uses the built-in symbol without any picture", () => {
    expect(lockupOf(DEFAULT_BRAND, false)).toEqual({ src: null, named: true, wide: false });
  });

  it("prefers the dark logo on dark surfaces only", () => {
    const brand = { ...DEFAULT_BRAND, logo: "/l", logo_dark: "/d", logo_name: false };
    expect(lockupOf(brand, true)).toEqual({ src: "/d", named: false, wide: true });
    expect(lockupOf(brand, false).src).toBe("/l");
    expect(lockupOf({ ...brand, logo_dark: null }, true).src).toBe("/l");
  });

  it("always writes the name beside an icon", () => {
    expect(lockupOf({ ...DEFAULT_BRAND, icon: "/i", logo_name: false }, true)).toEqual({
      src: "/i",
      named: true,
      wide: false,
    });
  });
});

it("makes a file name from the instance's name", () => {
  expect(fileSlug("Studio Lumière & Co.")).toBe("studio-lumiere-co");
  expect(fileSlug("写真")).toBe("gallery");
});
