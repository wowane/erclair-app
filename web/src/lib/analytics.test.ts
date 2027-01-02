import { expect, it } from "vitest";

import { isMarkup, isTracked } from "./analytics";

it("tracks the app, shared albums included", () => {
  for (const path of [
    "/",
    "/login",
    "/signup",
    "/forgot-password",
    "/space",
    "/a/some-slug",
    "/admin/settings/general",
  ])
    expect(isTracked(path), path).toBe(true);
});

it("never tracks pages whose address is a credential, nor the page that removes the script", () => {
  for (const path of [
    "/invite/token",
    "/signup/token",
    "/confirm-email/token",
    "/reset-password/token",
    "/admin/settings/analytics",
  ])
    expect(isTracked(path), path).toBe(false);
});

it("tells script tags from bare JavaScript", () => {
  expect(isMarkup("  <script></script>")).toBe(true);
  expect(isMarkup("window.x = 1 < 2")).toBe(false);
});
