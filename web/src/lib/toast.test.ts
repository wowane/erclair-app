import { afterEach, describe, expect, it } from "vitest";

import { dismiss, snapshot, toast } from "./toast";

afterEach(() => {
  for (const t of snapshot()) dismiss(t.id);
});

describe("toast store", () => {
  it("keeps the newest three", () => {
    for (const m of ["a", "b", "c", "d"]) toast.info(m);
    expect(snapshot().map((t) => t.message)).toEqual(["b", "c", "d"]);
  });

  it("renews a repeated message instead of stacking it", () => {
    const first = toast.error("Network down");
    const second = toast.error("Network down");
    expect(snapshot()).toHaveLength(1);
    expect(second).not.toBe(first);
  });

  it("keeps the same text of another kind apart, and errors last longer", () => {
    toast.error("Saved?");
    toast.success("Saved?");
    const [error, success] = snapshot();
    expect([error.kind, success.kind]).toEqual(["error", "success"]);
    expect(error.ms).toBeGreaterThan(success.ms);
  });

  it("dismisses one toast", () => {
    const id = toast.success("Done");
    toast.dismiss(id);
    expect(snapshot()).toHaveLength(0);
  });
});
