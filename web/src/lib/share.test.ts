import { describe, expect, it } from "vitest";

import { dayRange, displayUrl, sharePath, shareUrl, slugInput } from "./share";

const plain = (s: string | null) => s?.replace(/[   ]/g, " ");

describe("share urls", () => {
  it("builds the short public address", () => {
    expect(sharePath("mariage-claire")).toBe("/a/mariage-claire");
    expect(shareUrl("https://photos.studio.fr", "gala")).toBe("https://photos.studio.fr/a/gala");
    expect(displayUrl("https://photos.studio.fr/a/gala")).toBe("photos.studio.fr/a/gala");
    expect(displayUrl("http://localhost:3001/a/gala")).toBe("localhost:3001/a/gala");
  });
});

describe("slugInput", () => {
  it.each([
    ["Mariage Claire", "mariage-claire"],
    ["Gala d'été", "gala-d-ete"],
    ["  -claire--tom", "claire-tom"],
    ["claire-", "claire-"], // a hyphen being typed is kept until the next word
    ["x".repeat(80), "x".repeat(60)],
  ])("%s -> %s", (typed, slug) => {
    expect(slugInput(typed)).toBe(slug);
  });
});

describe("dayRange", () => {
  it("shows one day, or the span of the event", () => {
    expect(dayRange("2026-11-17T10:00:00Z", "2026-11-17T18:00:00Z")).toBe("17 novembre 2026");
    expect(plain(dayRange("2026-11-16T10:00:00Z", "2026-11-17T10:00:00Z"))).toMatch(/^16.+17 novembre 2026$/);
    expect(dayRange(null, null)).toBeNull();
  });
});
