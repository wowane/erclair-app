import { describe, expect, it } from "vitest";

import { leavingTo } from "./leave";

const click = { button: 0, metaKey: false, ctrlKey: false, shiftKey: false, altKey: false, defaultPrevented: false };
const link = { href: "/admin/settings/email", target: "", download: false };
const here = "https://x.test/admin/settings/customize";

describe("leavingTo", () => {
  it("names the screen a plain click leads to", () => {
    expect(leavingTo(click, link, here)).toBe("/admin/settings/email");
    expect(leavingTo(click, { ...link, href: "https://x.test/albums?q=1#top" }, here)).toBe("/albums?q=1#top");
  });

  it.each([
    ["a middle click", { ...click, button: 1 }, link],
    ["a new tab by keyboard", { ...click, metaKey: true }, link],
    ["a click already handled", { ...click, defaultPrevented: true }, link],
    ["a link opening elsewhere", click, { ...link, target: "_blank" }],
    ["a download", click, { ...link, download: true }],
    ["the same page", click, { ...link, href: `${here}#brand-theme` }],
    ["another site", click, { ...link, href: "https://erclair.test/" }],
    ["an e-mail address", click, { ...link, href: "mailto:a@x.test" }],
  ])("lets %s be", (_, event, target) => expect(leavingTo(event, target, here)).toBeNull());
});
