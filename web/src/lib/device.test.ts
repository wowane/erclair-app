import { describe, expect, it } from "vitest";

import { phoneOs } from "./device";

describe("phoneOs", () => {
  it("recognises an iPhone and an Android phone", () => {
    expect(phoneOs("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Safari/604.1")).toBe("ios");
    expect(phoneOs("Mozilla/5.0 (Linux; Android 14; Pixel 8) Chrome/120 Mobile Safari/537.36")).toBe("android");
  });
  it("treats an iPad posing as a Mac as iOS, but not a real Mac", () => {
    const mac = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Safari/605.1.15";
    expect(phoneOs(mac, 5)).toBe("ios");
    expect(phoneOs(mac, 0)).toBeNull();
  });
  it("answers null on other computers", () => {
    expect(phoneOs("Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120")).toBeNull();
  });
});
