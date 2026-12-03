import { describe, expect, it } from "vitest";

import { cameraIsLive, LIVE_WINDOW_MS } from "./camera";

const now = Date.parse("2026-09-19T16:00:00Z");

describe("cameraIsLive", () => {
  it("is live right after a login", () => {
    expect(cameraIsLive("2026-09-19T15:59:30Z", now)).toBe(true);
  });

  it("stops being live after the window", () => {
    expect(cameraIsLive(new Date(now - LIVE_WINDOW_MS - 1000).toISOString(), now)).toBe(false);
  });

  it("is not live for a camera that never connected", () => {
    expect(cameraIsLive(null, now)).toBe(false);
    expect(cameraIsLive(undefined, now)).toBe(false);
  });
});
