import type { Archive } from "@/lib/api/types";

/** What the download menu offers for an archive. `none`: nothing to press (guests of a live album wait for its end). */
export type ArchiveAction = "download" | "prepare" | "update" | "retry" | "wait" | "none";

/** Guests never start a build while the album is live: every new photo would make it stale at once. */
export function archiveAction(archive: Archive, { guest = false, live = false } = {}): ArchiveAction {
  if (archive.state === "ready") return "download";
  if (archive.state === "preparing") return "wait";
  if (guest && live) return "none";
  return { none: "prepare", stale: "update", failed: "retry" }[archive.state] as ArchiveAction;
}

/** Share of the files written so far, 0–100; null before the build has started counting. */
export function progressPercent(archive: Archive): number | null {
  const p = archive.progress;
  if (!p || p.total <= 0) return null;
  return Math.min(100, Math.floor((p.done / p.total) * 100));
}

/** Whether the menu should keep asking for news (a build is on its way). */
export const anyPreparing = (archives: Archive[]) => archives.some((a) => a.state === "preparing");
