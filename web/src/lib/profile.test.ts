import { describe, expect, it } from "vitest";

import { editValue, knownLinks, LINK_KINDS, LINK_SPECS, telHref, websiteLabel, whatsappHref } from "./profile";

describe("profile links", () => {
  it("builds a dialable tel: link", () => {
    expect(telHref("+33 6 12 34 56 78")).toBe("tel:+33612345678");
    expect(telHref("(01) 23.45-67")).toBe("tel:01234567");
  });

  it("opens WhatsApp on the international number", () => {
    expect(whatsappHref("+33 6 12 34 56 78")).toBe("https://wa.me/33612345678");
    expect(whatsappHref("0033 6 12 34 56 78")).toBe("https://wa.me/33612345678");
  });

  it("shows a website the way it is spoken", () => {
    expect(websiteLabel("https://www.atelier-moreau.fr")).toBe("atelier-moreau.fr");
    expect(websiteLabel("http://example.com/portfolio/")).toBe("example.com/portfolio");
  });

  it("has a logo and an action for every kind", () => {
    for (const kind of LINK_KINDS) expect(LINK_SPECS[kind].href("x.fr").length).toBeGreaterThan(0);
    expect(LINK_SPECS.instagram.href("atelier.moreau")).toBe("https://www.instagram.com/atelier.moreau");
    expect(LINK_SPECS.tiktok.href("ines.m")).toBe("https://www.tiktok.com/@ines.m");
    expect(LINK_SPECS.email.href("a@b.fr")).toBe("mailto:a@b.fr");
    expect(LINK_SPECS.x.label("ines")).toBe("@ines");
  });

  it("only external kinds open a new tab", () => {
    expect(LINK_SPECS.phone.external || LINK_SPECS.email.external).toBe(false);
    expect(LINK_SPECS.website.external).toBe(true);
  });

  it("skips kinds it does not know and types handles with their @", () => {
    const links = [
      { kind: "instagram", value: "ines" },
      { kind: "myspace", value: "tom" },
    ];
    expect(knownLinks(links)).toEqual([links[0]]);
    expect(editValue(links[0]!)).toBe("@ines");
    expect(editValue({ kind: "website", value: "https://a.fr" })).toBe("https://a.fr");
  });
});
