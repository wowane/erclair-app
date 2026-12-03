import { describe, expect, it } from "vitest";

import type { InstanceSetting } from "./api/types";
import { DEFAULT_BRAND } from "./brand";
import { changesOf, draftOf, pickTheme, previewOf } from "./brandingDraft";

const settings = (values: Record<string, string>) =>
  Object.entries(values).map(([key, value]) => ({ key, value }) as InstanceSetting);

describe("draftOf", () => {
  it("starts from the defaults", () => {
    expect(draftOf([])).toEqual({
      name: "",
      tagline: "",
      logoName: true,
      theme: "sage",
      colors: null,
      footerText: "",
      links: [],
      signature: true,
    });
  });

  it("reads the saved values, ignoring a broken list of links", () => {
    const draft = draftOf(settings({ theme: "lagoon", footer_signature: "false", footer_links: "oops" }));
    expect(draft).toMatchObject({ theme: "lagoon", signature: false, links: [] });
  });
});

describe("changesOf", () => {
  const saved = draftOf(settings({ brand_name: "Lumen", theme: "lagoon" }));

  it("is empty when nothing changed, spaces and blank links aside", () => {
    expect(changesOf({ ...saved, name: " Lumen ", links: [{ id: 0, label: " ", url: "" }] }, saved)).toEqual({});
  });

  it("sends only what differs, defaults as null", () => {
    const draft = { ...saved, name: "", theme: "sage" as const, signature: false };
    expect(changesOf(draft, saved)).toEqual({ brand_name: null, theme: null, footer_signature: "false" });
  });

  it("keeps a half-filled link, so the API can say what is wrong", () => {
    const draft = { ...saved, links: [{ id: 3, label: "Legal", url: "" }] };
    expect(changesOf(draft, saved)).toEqual({ footer_links: '[{"label":"Legal","url":""}]' });
  });
});

describe("custom colours", () => {
  const saved = draftOf(settings({ theme: "lagoon" }));
  const lagoon = { brand: "#064e5c", accent: "#35e0c8", background: "#eef3f3" };

  it("start from the theme worn until then, then stay", () => {
    expect(pickTheme(saved, "custom")).toEqual({ theme: "custom", colors: lagoon });
    const mine = { ...lagoon, brand: "#000000" };
    expect(pickTheme({ ...saved, colors: mine }, "custom")).toEqual({ theme: "custom" });
  });

  it("are saved legible, and only while worn", () => {
    const draft = { ...saved, theme: "custom" as const, colors: { ...lagoon, background: "#EEF3F3" } };
    expect(changesOf(draft, saved)).toEqual({ theme: "custom", theme_colors: "#064e5c #35e0c8 #eef3f3" });
    expect(changesOf({ ...saved, colors: lagoon }, saved)).toEqual({});
    const tooLight = { ...draft, colors: { ...lagoon, brand: "#ffffff" } };
    expect(changesOf(tooLight, saved).theme_colors).not.toContain("#ffffff #");
  });

  it("are read back from the settings", () => {
    const draft = draftOf(settings({ theme: "custom", theme_colors: "#064e5c #35e0c8 #eef3f3" }));
    expect(draft).toMatchObject({ theme: "custom", colors: lagoon });
  });
});

describe("previewOf", () => {
  it("shows the draft over the uploaded pictures, without unfinished links", () => {
    const draft = { ...draftOf([]), links: [{ id: 0, label: "Legal", url: "" }] };
    expect(previewOf(draft, { ...DEFAULT_BRAND, logo: "/l" })).toMatchObject({
      name: "erclair",
      logo: "/l",
      footer_links: [],
    });
  });
});
