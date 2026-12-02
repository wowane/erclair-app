import { describe, expect, it } from "vitest";

import { t } from "@/i18n";

import { ago, aperture, bytes, clock, date, dayLabel, duration, focal, initials, plural, shutter } from "./format";

// French formatting uses narrow no-break spaces: compare with plain spaces.
const plain = (s: string) => s.replace(/[  ]/g, " ");

describe("bytes", () => {
  it.each([
    [0, "0 o"],
    [null, "0 o"],
    [512, "512 o"],
    [1536, "1,5 Ko"],
    [10 * 1024 * 1024, "10 Mo"],
    [3.25 * 1024 ** 3, "3,3 Go"],
    [5 * 1024 ** 5, "5 120 To"], // capped at the largest unit
  ])("%s -> %s", (n, out) => {
    expect(plain(bytes(n))).toBe(out);
  });
});

describe("ago", () => {
  const now = Date.parse("2026-11-17T12:00:00Z");
  const at = (secondsAgo: number) => new Date(now - secondsAgo * 1000).toISOString();

  it.each([
    [10, t.time.justNow],
    [5 * 60, "il y a 5 minutes"],
    [3 * 3600, "il y a 3 heures"],
    [86400, "hier"],
    [-3600, "dans 1 heure"],
  ])("%ss ago", (seconds, out) => {
    expect(plain(ago(at(seconds), now))).toBe(out);
  });

  it("falls back to a full date after a month", () => {
    expect(ago(at(40 * 86400), now)).toBe(date(at(40 * 86400)));
  });

  it("says never without a date", () => {
    expect(ago(null)).toBe(t.time.never);
  });
});

describe("initials", () => {
  it.each([
    ["Léa Dupont", "LD"],
    ["jean-édouard martin", "JÉ"],
    ["  Inès  ", "I"],
    ["Anne Marie Claire", "AM"],
  ])("%s -> %s", (name, out) => {
    expect(initials(name)).toBe(out);
  });
});

it("plural picks the form from the count", () => {
  expect(plural(1, ["photo", "photos"])).toBe("1 photo");
  expect(plural(0, ["photo", "photos"])).toBe("0 photo"); // French: 0 is singular
  expect(plain(plural(1200, ["photo", "photos"]))).toBe("1 200 photos");
});

it("date has a placeholder for missing values", () => {
  expect(date(undefined)).toBe("—");
  expect(plain(date("2026-11-17T10:00:00Z"))).toMatch(/17 nov\. 2026/);
});

describe("duration", () => {
  it.each([
    [20_000, t.time.underAMinute],
    [34 * 60_000, "34 min"],
    [120 * 60_000, "2 h"],
    [(4 * 60 + 5) * 60_000, "4 h 05"],
  ])("%s ms -> %s", (ms, out) => {
    expect(duration(ms)).toBe(out);
  });
});

describe("dayLabel", () => {
  // Local noon on 17 November 2026, whatever the machine's time zone.
  const now = new Date(2026, 10, 17, 12).getTime();
  const local = (y: number, m: number, d: number, h = 9) => new Date(y, m, d, h).toISOString();

  it.each([
    [local(2026, 10, 17, 0), t.time.today],
    [local(2026, 10, 16, 23), t.time.yesterday],
    [local(2026, 10, 14), "Samedi 14 novembre"],
    [local(2025, 11, 31), "Mercredi 31 décembre 2025"],
  ])("%s -> %s", (iso, out) => {
    expect(dayLabel(iso, now)).toBe(out);
  });
});

describe("clock", () => {
  it("shows local hours and minutes, seconds on demand", () => {
    const iso = new Date(2026, 10, 17, 9, 5, 7).toISOString();
    expect(clock(iso)).toBe("09:05");
    expect(clock(iso, true)).toBe("09:05:07");
  });
});

describe("exposure settings", () => {
  it.each([
    [0.004, "1/250 s"],
    [1 / 8000, "1/8 000 s"],
    [1 / 3, "1/3 s"],
    [0.4, "1/2,5 s"],
    [1, "1 s"],
    [2.5, "2,5 s"],
    [30, "30 s"],
  ])("shutter %s -> %s", (s, out) => {
    expect(plain(shutter(s))).toBe(out);
  });

  it("formats focal length and aperture", () => {
    expect(focal(35)).toBe("35 mm");
    expect(focal(4.25)).toBe("4,3 mm");
    expect(aperture(2.8)).toBe("ƒ/2,8");
    expect(aperture(8)).toBe("ƒ/8");
  });
});
