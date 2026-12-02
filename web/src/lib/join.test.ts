import { describe, expect, it } from "vitest";

import { suggestLogin } from "./join";

describe("suggestLogin", () => {
  it("takes the part before the @", () => {
    expect(suggestLogin("Lea.Dupont@Example.com")).toBe("lea.dupont");
  });
  it("drops accents and unsupported characters", () => {
    expect(suggestLogin("léa dupont@x.fr")).toBe("lea.dupont");
  });
  it("never starts with a separator", () => {
    expect(suggestLogin("_-x1@x.fr")).toBe("x1");
  });
});
