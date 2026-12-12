import { describe, expect, it } from "vitest";

import type { Archive } from "@/lib/api/types";
import { anyPreparing, archiveAction, progressPercent } from "./archives";

const archive = (fields: Partial<Archive> = {}): Archive => ({
  kind: "jpeg",
  state: "none",
  count: 3,
  estimated_bytes: 3000,
  size_bytes: null,
  built_at: null,
  progress: null,
  ...fields,
});

describe("archiveAction", () => {
  it.each([
    ["ready", "download"],
    ["preparing", "wait"],
    ["none", "prepare"],
    ["stale", "update"],
    ["failed", "retry"],
  ] as const)("the photographer, %s: %s", (state, action) => {
    expect(archiveAction(archive({ state }))).toBe(action);
    expect(archiveAction(archive({ state }), { live: true })).toBe(action); // "prepare now" during the live
  });

  it("guests of a live album may download a ready archive but never start one", () => {
    const live = { guest: true, live: true };
    expect(archiveAction(archive({ kind: "guest", state: "ready" }), live)).toBe("download");
    expect(archiveAction(archive({ kind: "guest", state: "preparing" }), live)).toBe("wait");
    for (const state of ["none", "stale", "failed"] as const)
      expect(archiveAction(archive({ kind: "guest", state }), live)).toBe("none");
    expect(archiveAction(archive({ kind: "guest" }), { guest: true })).toBe("prepare");
  });
});

describe("progressPercent", () => {
  it("counts files written, rounded down, never above 100", () => {
    expect(progressPercent(archive({ progress: { done: 1, total: 3 } }))).toBe(33);
    expect(progressPercent(archive({ progress: { done: 5, total: 4 } }))).toBe(100);
  });

  it("is unknown before the build counts", () => {
    expect(progressPercent(archive())).toBeNull();
    expect(progressPercent(archive({ progress: { done: 0, total: 0 } }))).toBeNull();
  });
});

it("keeps polling while a build is on its way", () => {
  expect(anyPreparing([archive(), archive({ state: "preparing" })])).toBe(true);
  expect(anyPreparing([archive({ state: "ready" })])).toBe(false);
});
