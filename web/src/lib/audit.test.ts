import { describe, expect, it } from "vitest";

import type { AuditEvent } from "./api/types";
import { auditQuery, byDay, detailLine, NO_FILTERS } from "./audit";

describe("auditQuery", () => {
  it("leaves empty filters out", () => {
    expect(auditQuery(NO_FILTERS)).toBe("");
    expect(auditQuery(NO_FILTERS, { format: "csv" })).toBe("format=csv");
  });

  it("sends the filters, trimmed, with the end day included", () => {
    const q = auditQuery({ action: "mfa.reset", user: " lea ", since: "2026-11-01", until: "2026-11-30" });
    expect(Object.fromEntries(new URLSearchParams(q))).toEqual({
      action: "mfa.reset",
      user: "lea",
      since: "2026-11-01",
      until: "2026-12-01",
    });
  });

  it("rolls the end day over a year", () => {
    expect(new URLSearchParams(auditQuery({ ...NO_FILTERS, until: "2026-12-31" })).get("until")).toBe("2027-01-01");
  });
});

describe("detailLine", () => {
  it("is empty without detail", () => expect(detailLine(null)).toBe(""));
  it("joins the pairs and lists", () =>
    expect(detailLine({ method: "totp", keys: ["a", "b"] })).toBe("method: totp · keys: a, b"));
});

describe("byDay", () => {
  // Local instants (no offset): the grouping follows the reader's calendar.
  const event = (id: number, at: string) => ({ id, at }) as AuditEvent;

  it("is empty without events", () => expect(byDay([])).toEqual([]));
  it("groups the events of a day, keeping their order", () => {
    const days = byDay([
      event(3, "2026-11-15T00:10:00"),
      event(2, "2026-11-14T23:50:00"),
      event(1, "2026-11-14T08:00:00"),
    ]);
    expect(days.map((d) => [d.key, d.events.map((e) => e.id)])).toEqual([
      ["2026-11-15", [3]],
      ["2026-11-14", [2, 1]],
    ]);
    expect(days[1].at).toBe("2026-11-14T23:50:00");
  });
});
