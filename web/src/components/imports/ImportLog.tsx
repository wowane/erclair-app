"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { BrandSymbol } from "@/components/brand/BrandMark";
import { PhotoInfo } from "@/components/photos/PhotoInfo";
import { PhotoViewer } from "@/components/photos/PhotoViewer";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { call } from "@/lib/api/client";
import type { ImportFile, ImportFiles, ImportOutcome, ImportSummary, ImportLog as Log, Photo } from "@/lib/api/types";
import { dayKey, dayLabel, num } from "@/lib/format";
import { FileRow, ImportChips, ImportPlace, ImportPreviews, ImportTimes, importMeta } from "./ImportParts";

type Filter = "all" | ImportOutcome;

/** The import log: imports grouped by day, each one unfolding into its files.
 *  `first` comes from the server (refreshed live); older imports are fetched here.
 *  `apiPath`: `/me/imports`, or `/admin/users/<id>/imports` for the admin.
 *  `initialOpen`: an import id to unfold on arrival. */
export function ImportLog({ first, apiPath, initialOpen }: { first: Log; apiPath: string; initialOpen?: string }) {
  const [older, setOlder] = useState<ImportSummary[]>([]);
  const [before, setBefore] = useState(first.next_before);
  const [loading, setLoading] = useState(false);
  // The import asked for (from the space card), else the one being received right now.
  const [open, setOpen] = useState<string | null>(initialOpen ?? (first.imports[0]?.live ? first.imports[0].id : null));

  const imports = useMemo(() => {
    const ids = new Set(first.imports.map((i) => i.id));
    return [...first.imports, ...older.filter((i) => !ids.has(i.id))];
  }, [first.imports, older]);

  const days = useMemo(() => {
    const groups: { key: string; at: string; items: ImportSummary[] }[] = [];
    for (const imp of imports) {
      const key = dayKey(imp.started_at);
      const last = groups[groups.length - 1];
      if (last?.key === key) last.items.push(imp);
      else groups.push({ key, at: imp.started_at, items: [imp] });
    }
    return groups;
  }, [imports]);

  async function loadOlder() {
    if (!before) return;
    setLoading(true);
    try {
      const page = await call<Log>("GET", `${apiPath}?before=${encodeURIComponent(before)}`);
      setOlder((o) => [...o, ...page.imports]);
      setBefore(page.next_before);
    } finally {
      setLoading(false);
    }
  }

  if (imports.length === 0)
    return (
      <div className="card empty">
        <div className="ill">
          <BrandSymbol size={64} />
        </div>
        <h3>{t.journal.emptyTitle}</h3>
        <p>{t.journal.emptyText}</p>
      </div>
    );

  return (
    <div className="stack" style={{ gap: 20 }}>
      {days.map((day) => (
        <section key={day.key} className="imp-day" aria-label={dayLabel(day.at)}>
          <h2 className="imp-day-title" suppressHydrationWarning>
            {dayLabel(day.at)}
          </h2>
          <ul className="imp-list">
            {day.items.map((imp) => (
              <ImportItem
                key={imp.id}
                imp={imp}
                apiPath={apiPath}
                open={open === imp.id}
                onToggle={() => setOpen(open === imp.id ? null : imp.id)}
              />
            ))}
          </ul>
        </section>
      ))}
      {before && (
        <button
          type="button"
          className="btn btn-ghost"
          style={{ alignSelf: "center" }}
          onClick={loadOlder}
          disabled={loading}
        >
          {loading ? t.journal.loading : t.journal.moreImports}
        </button>
      )}
      <p className="muted small" style={{ textAlign: "center" }}>
        {t.journal.grouping(first.gap_minutes)}
      </p>
    </div>
  );
}

function ImportItem({
  imp,
  apiPath,
  open,
  onToggle,
}: {
  imp: ImportSummary;
  apiPath: string;
  open: boolean;
  onToggle: () => void;
}) {
  const panel = `imp-${imp.id}`;
  return (
    <li className={`imp${open ? " is-open" : ""}${imp.live ? " is-live" : ""}`}>
      <button type="button" className="imp-head" aria-expanded={open} aria-controls={panel} onClick={onToggle}>
        <span className="imp-body">
          <ImportTimes imp={imp} />
          <ImportPlace imp={imp} />
          <span className="imp-meta" suppressHydrationWarning>
            {importMeta(imp)}
          </span>
          <ImportChips imp={imp} />
        </span>
        <ImportPreviews imp={imp} />
        <Icon name="chevronDown" className="imp-chev" />
      </button>
      {open && (
        <div id={panel} className="imp-detail">
          <ImportFilesPanel imp={imp} apiPath={apiPath} />
        </div>
      )}
    </li>
  );
}

function ImportFilesPanel({ imp, apiPath }: { imp: ImportSummary; apiPath: string }) {
  const [filter, setFilter] = useState<Filter>("all");
  const [files, setFiles] = useState<ImportFile[] | null>(null);
  const [cursor, setCursor] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [loading, setLoading] = useState(false);
  const [viewing, setViewing] = useState<string | null>(null);
  const url = `${apiPath}/${imp.id}/files?outcome=${filter}`;
  const loaded = useRef<string | null>(null); // the url whose first page is shown

  // First page on open, on a filter change, and whenever a live import receives a file: new files
  // go on top, the older pages already loaded stay.
  useEffect(() => {
    let cancelled = false;
    call<ImportFiles>("GET", url)
      .then((page) => {
        if (cancelled) return;
        setFailed(false);
        if (loaded.current !== url) {
          loaded.current = url;
          setFiles(page.files);
          setCursor(page.next_cursor);
          return;
        }
        const fresh = new Set(page.files.map((f) => f.id));
        setFiles((prev) => [...page.files, ...(prev ?? []).filter((f) => !fresh.has(f.id))]);
      })
      .catch(() => !cancelled && setFailed(true));
    return () => {
      cancelled = true;
    };
  }, [url, imp.counts.total, imp.counts.processing]);

  function pick(f: Filter) {
    if (f === filter) return;
    setFiles(null);
    setCursor(null);
    setFilter(f);
  }

  async function more() {
    if (!cursor) return;
    setLoading(true);
    try {
      const page = await call<ImportFiles>("GET", `${url}&cursor=${encodeURIComponent(cursor)}`);
      setFiles((prev) => [...(prev ?? []), ...page.files]);
      setCursor(page.next_cursor);
    } catch {
      setFailed(true);
    } finally {
      setLoading(false);
    }
  }

  // The viewer browses the photos listed here, each once (a duplicate points at its original).
  const photos = useMemo(() => {
    const seen = new Map<string, Photo>();
    for (const f of files ?? []) if (f.photo && !seen.has(f.photo.id)) seen.set(f.photo.id, f.photo);
    return [...seen.values()];
  }, [files]);
  const index = viewing === null ? -1 : photos.findIndex((p) => p.id === viewing);

  const c = imp.counts;
  const filters: [Filter, number][] = [
    ["all", c.total],
    ["stored", c.stored],
    ["duplicate", c.duplicate],
    ["rejected", c.rejected],
  ];

  return (
    <>
      <div className="seg imp-filters" role="group" aria-label={t.journal.filterLabel}>
        {filters
          .filter(([f, n]) => f === "all" || n > 0)
          .map(([f, n]) => (
            <button key={f} type="button" aria-pressed={filter === f} onClick={() => pick(f)}>
              {t.journal.filters[f]} <span className="imp-count">{num(n)}</span>
            </button>
          ))}
      </div>

      {failed && !files ? (
        <p className="alert alert-warn">{t.journal.loadError}</p>
      ) : files === null ? (
        <p className="muted small imp-loading">
          <span className="spinner" aria-hidden="true" /> {t.journal.loading}
        </p>
      ) : files.length === 0 ? (
        <p className="muted imp-loading">{t.journal.emptyFilter}</p>
      ) : (
        <ol className="imp-files" aria-label={t.journal.cols.file}>
          {files.map((f) => (
            <FileRow key={f.id} file={f} onView={f.photo ? () => setViewing(f.photo!.id) : undefined} />
          ))}
        </ol>
      )}

      {cursor && files && (
        <button
          type="button"
          className="btn btn-ghost btn-sm"
          style={{ alignSelf: "center" }}
          onClick={more}
          disabled={loading}
        >
          {loading ? t.journal.loading : t.journal.moreFiles}
        </button>
      )}

      {index >= 0 && (
        <PhotoViewer
          photos={photos}
          index={index}
          onIndex={(i) => setViewing(photos[i]!.id)}
          onClose={() => setViewing(null)}
          info={(p) => <PhotoInfo photo={p} />}
        />
      )}
    </>
  );
}
