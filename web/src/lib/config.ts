import type { ConfigEntry } from "@/lib/api/types";

/** Entries grouped in the order their groups first appear. */
export function byGroup(entries: ConfigEntry[]): [string, ConfigEntry[]][] {
  const groups = new Map<string, ConfigEntry[]>();
  for (const e of entries) groups.set(e.group, [...(groups.get(e.group) ?? []), e]);
  return [...groups];
}
