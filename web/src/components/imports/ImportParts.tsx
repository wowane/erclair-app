"use client";

import { useState } from "react";
import { useBlur, useImgLoaded } from "@/components/photos/PhotoImage";
import { t } from "@/i18n";
import type { ImportFile, ImportSummary, Photo } from "@/lib/api/types";
import { ago, bytes, clock, duration, FORMAT_LABEL } from "@/lib/format";
import { fileState, importChips, importPlace, TONE_CLASS } from "@/lib/imports";

/** Small square thumbnail: the worker's thumbnail over its blurhash, or the format as a tile. */
export function ImportThumb({ photo }: { photo: Photo | null }) {
  const blur = useBlur(photo ?? { blurhash: null });
  const { loaded, bind } = useImgLoaded();
  const [broken, setBroken] = useState(false);
  if (!photo?.has_thumb || broken)
    return (
      <span className={`imp-thumb is-empty ${photo?.format ?? ""}`} aria-hidden="true">
        {photo ? FORMAT_LABEL[photo.format] : ""}
      </span>
    );
  return (
    <span className="imp-thumb" style={{ backgroundImage: blur }} aria-hidden="true">
      <img
        src={`/api/photos/${photo.id}/thumb`}
        alt=""
        loading="lazy"
        decoding="async"
        className={loaded ? "loaded" : undefined}
        {...bind}
        onError={() => setBroken(true)}
      />
    </span>
  );
}

/** Start time in large type, then the end (or "En cours"). */
export function ImportTimes({ imp }: { imp: ImportSummary }) {
  return (
    <span className="imp-times">
      <strong suppressHydrationWarning>{clock(imp.started_at)}</strong>
      {imp.live ? (
        <span className="pill pill-live">
          <span className="dot" />
          {t.journal.live}
        </span>
      ) : (
        <span className="muted small" suppressHydrationWarning>
          {t.journal.until(clock(imp.ended_at))}
        </span>
      )}
    </span>
  );
}

/** "Sony ILCE-7M4 · 4 h 45 · 1,2 Go reçus", or "… · dernier fichier il y a 2 min" while live. */
export function importMeta(imp: ImportSummary): string {
  const span = Date.parse(imp.ended_at) - Date.parse(imp.started_at);
  return [
    imp.cameras.length ? imp.cameras.join(", ") : null,
    imp.live ? t.journal.lastFile(ago(imp.ended_at)) : duration(span),
    t.journal.received(bytes(imp.received_bytes)),
  ]
    .filter(Boolean)
    .join(" · ");
}

export function ImportPlace({ imp }: { imp: ImportSummary }) {
  return <span className="imp-place">{importPlace(imp)}</span>;
}

export function ImportChips({ imp }: { imp: ImportSummary }) {
  return (
    <span className="imp-chips">
      {importChips(imp).map((c) => (
        <span key={c.label} className={TONE_CLASS[c.tone]}>
          {c.label}
        </span>
      ))}
    </span>
  );
}

/** Overlapping thumbnails of the import's latest photos, and how many more there are. */
export function ImportPreviews({ imp, max = 5 }: { imp: ImportSummary; max?: number }) {
  const shown = imp.previews.slice(0, max);
  const more = imp.counts.stored - imp.counts.deleted - shown.length;
  if (shown.length === 0) return null;
  return (
    <span className="imp-previews" aria-hidden="true">
      {shown.map((p) => (
        <ImportThumb key={p.id} photo={p} />
      ))}
      {more > 0 && <span className="imp-more">{t.journal.morePreviews(more)}</span>}
    </span>
  );
}

/** One received file: time, thumbnail, name, what happened to it. Opens the viewer when it has a photo.
 *  `log`: the import log, time first. `feed`: the space's card, time next to the status. */
export function FileRow({
  file,
  onView,
  layout = "log",
}: {
  file: ImportFile;
  onView?: () => void;
  layout?: "log" | "feed";
}) {
  const state = fileState(file);
  const content = (
    <>
      <time className="imp-time" dateTime={file.received_at} title={ago(file.received_at)} suppressHydrationWarning>
        {clock(file.received_at, true)}
      </time>
      <ImportThumb photo={file.outcome === "rejected" ? null : file.photo} />
      <span className="imp-file">
        <span className="imp-name" title={file.ftp_path}>
          {file.name}
        </span>
        <span className="imp-note">{state.note}</span>
      </span>
      <span className={`${TONE_CLASS[state.tone]} imp-status`}>
        {state.tone === "wait" && <span className="spinner" aria-hidden="true" />}
        {state.label}
      </span>
    </>
  );
  return (
    <li className={`imp-row tone-${state.tone}${layout === "feed" ? " is-feed" : ""}`}>
      {onView ? (
        <button type="button" className="imp-row-in" onClick={onView}>
          {content}
        </button>
      ) : (
        <div className="imp-row-in">{content}</div>
      )}
    </li>
  );
}
