import { describe, expect, it } from "vitest";

import { t } from "@/i18n";
import type { ImportFile, ImportSummary, Photo } from "@/lib/api/types";
import { fileState, importChips, importPlace } from "./imports";

const plain = (s: string) => s.replace(/[  ]/g, " ");

const photo = (status: Photo["status"] = "ready") => ({ id: "p1", status, format: "jpeg" }) as Photo;

const summary = (over: Partial<ImportSummary> = {}): ImportSummary => ({
  id: "1",
  started_at: "2026-11-14T13:02:00Z",
  ended_at: "2026-11-14T17:47:00Z",
  live: false,
  counts: { total: 0, stored: 0, duplicate: 0, rejected: 0, fitted: 0, deleted: 0, processing: 0, failed: 0 },
  received_bytes: 0,
  stored_bytes: 0,
  cameras: [],
  albums: [],
  in_roll: false,
  previews: [],
  ...over,
});

const file = (over: Partial<ImportFile> = {}): ImportFile => ({
  id: "1",
  received_at: "2026-11-14T17:47:09Z",
  name: "DSC1.JPG",
  ftp_path: "/DCIM/DSC1.JPG",
  size_bytes: 11 * 1024 * 1024,
  stored_bytes: 11 * 1024 * 1024,
  outcome: "stored",
  reason: null,
  album: null,
  photo: photo(),
  ...over,
});

describe("importPlace", () => {
  const wedding = { id: "a", name: "Mariage" };
  it.each([
    [[], false, t.journal.nothingKept],
    [[], true, t.journal.roll],
    [[wedding], false, "Mariage"],
    [[wedding], true, `Mariage · ${t.journal.roll}`],
    [[wedding, { id: "b", name: "Cocktail" }], true, t.journal.albumsN(3)],
  ])("%j, roll %s", (albums, inRoll, out) => {
    expect(importPlace(summary({ albums, in_roll: inRoll }))).toBe(out);
  });
});

describe("importChips", () => {
  it("lists non-zero counts, kept photos first", () => {
    const counts = { total: 9, stored: 6, duplicate: 1, rejected: 2, fitted: 0, deleted: 1, processing: 0, failed: 1 };
    expect(importChips(summary({ counts }))).toEqual([
      { tone: "ok", label: "5 importées" },
      { tone: "warn", label: "1 sans aperçu" },
      { tone: "bad", label: "2 refusés" },
      { tone: "off", label: "1 doublon" },
      { tone: "off", label: "1 supprimée depuis" },
    ]);
  });
});

describe("fileState", () => {
  it("explains a fitted JPEG and where it went", () => {
    const s = fileState(file({ stored_bytes: 4 * 1024 * 1024, album: "Mariage" }));
    expect(s.tone).toBe("ok");
    expect(plain(s.note)).toBe("Allégée : 11 Mo → 4 Mo · dans Mariage");
  });

  it("keeps a file as uploaded in the camera roll", () => {
    expect(plain(fileState(file()).note)).toBe("11 Mo · dans Pellicule");
  });

  it.each([
    [file({ photo: photo("processing") }), "wait", t.journal.status.processing],
    [file({ photo: photo("failed") }), "warn", t.journal.status.failed],
    [file({ photo: null }), "off", t.journal.status.deleted],
    [file({ outcome: "duplicate" }), "off", t.journal.status.duplicate],
    [file({ outcome: "rejected", reason: "unsupported", photo: null }), "bad", t.journal.status.rejected],
  ])("%#", (f, tone, label) => {
    expect(fileState(f)).toMatchObject({ tone, label });
  });

  it("tells why a file was rejected", () => {
    expect(fileState(file({ outcome: "rejected", reason: "unsupported", photo: null })).note).toBe(
      t.journal.note.unsupported,
    );
    expect(fileState(file({ outcome: "rejected", reason: "mismatch", photo: null })).note).toBe(
      t.journal.note.mismatch,
    );
    expect(fileState(file({ outcome: "rejected", reason: "incomplete", photo: null }))).toEqual({
      tone: "bad",
      label: t.journal.status.rejected,
      note: t.journal.note.incomplete,
    });
    expect(fileState(file({ outcome: "rejected", reason: "excluded", photo: null }))).toEqual({
      tone: "off",
      label: t.journal.status.rejected,
      note: t.journal.note.excluded,
    });
  });
});
