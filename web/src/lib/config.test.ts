import { describe, expect, it } from "vitest";
import type { ConfigEntry } from "@/lib/api/types";
import { byGroup } from "./config";

describe("byGroup", () => {
  it("keeps the order of first appearance", () => {
    const e = (group: string, name: string): ConfigEntry => ({
      group,
      name,
      value: "",
      secret: false,
      set: null,
      default: false,
    });
    const grouped = byGroup([e("runtime", "Python"), e("storage", "API_S3_LIBRARY_BUCKET"), e("runtime", "Alembic")]);
    expect(grouped.map(([g, items]) => [g, items.map((i) => i.name)])).toEqual([
      ["runtime", ["Python", "Alembic"]],
      ["storage", ["API_S3_LIBRARY_BUCKET"]],
    ]);
  });
});
