import { t } from "@/i18n";
import type { ImportFile, ImportSummary } from "@/lib/api/types";
import { bytes } from "./format";

/** Visual tone of a status pill: `.pill` plus the matching modifier. */
export type Tone = "ok" | "wait" | "warn" | "off" | "bad";

export const TONE_CLASS: Record<Tone, string> = {
  ok: "pill",
  wait: "pill pill-soft",
  warn: "pill pill-warn",
  off: "pill pill-off",
  bad: "pill pill-danger",
};

/** Where the import's photos are now: an album, the camera roll, both, or nowhere (all deleted). */
export function importPlace(imp: ImportSummary): string {
  const places = [...imp.albums.map((a) => a.name), ...(imp.in_roll ? [t.journal.roll] : [])];
  if (places.length === 0) return t.journal.nothingKept;
  if (places.length <= 2) return places.join(" · ");
  return t.journal.albumsN(places.length);
}

/** Non-zero counts worth a chip, most important first. */
export function importChips(imp: ImportSummary): { tone: Tone; label: string }[] {
  const c = imp.counts;
  const chips: [number, Tone, (n: number) => string][] = [
    [c.stored - c.deleted, "ok", t.journal.counts.stored],
    [c.processing, "wait", t.journal.counts.processing],
    [c.failed, "warn", t.journal.counts.failed],
    [c.rejected, "bad", t.journal.counts.rejected],
    [c.duplicate, "off", t.journal.counts.duplicate],
    [c.deleted, "off", t.journal.counts.deleted],
  ];
  return chips.filter(([n]) => n > 0).map(([n, tone, label]) => ({ tone, label: label(n) }));
}

/** A file's status pill and the line explaining it. */
export function fileState(f: ImportFile): { tone: Tone; label: string; note: string } {
  const s = t.journal.status;
  const n = t.journal.note;
  if (f.outcome === "rejected") {
    // A format the server does not import is a choice, not a fault: shown like a duplicate.
    if (f.reason === "excluded") return { tone: "off", label: s.rejected, note: n.excluded };
    const note = f.reason === "unsupported" ? n.unsupported : f.reason === "incomplete" ? n.incomplete : n.mismatch;
    return { tone: "bad", label: s.rejected, note };
  }
  if (f.outcome === "duplicate") return { tone: "off", label: s.duplicate, note: n.duplicate };
  if (!f.photo) return { tone: "off", label: s.deleted, note: n.deleted };
  const size =
    f.stored_bytes !== null && f.stored_bytes < f.size_bytes
      ? n.fitted(bytes(f.size_bytes), bytes(f.stored_bytes))
      : n.kept(bytes(f.size_bytes));
  const note = `${size} · ${n.into(f.album ?? t.journal.roll)}`;
  if (f.photo.status === "processing") return { tone: "wait", label: s.processing, note };
  if (f.photo.status === "failed") return { tone: "warn", label: s.failed, note };
  return { tone: "ok", label: s.stored, note };
}
