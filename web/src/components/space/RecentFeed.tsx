"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { BrandSymbol } from "@/components/brand/BrandMark";
import { FileRow, ImportChips, ImportPlace } from "@/components/imports/ImportParts";
import { PhotoInfo } from "@/components/photos/PhotoInfo";
import { PhotoViewer } from "@/components/photos/PhotoViewer";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import type { ImportFile, ImportSummary, Photo } from "@/lib/api/types";
import { clock } from "@/lib/format";

/** The space's import log: each received file on its own line (preview + what happened to it),
 *  under the import it belongs to. A tap opens the photo; an import header opens the import log there. */
export function RecentFeed({
  files,
  imports,
  journalHref,
  empty,
}: {
  files: ImportFile[];
  imports: ImportSummary[];
  journalHref: string;
  empty: string;
}) {
  const [viewing, setViewing] = useState<string | null>(null);

  // Consecutive files of the same import share one header (files and imports are both newest first).
  const groups = useMemo(() => {
    const out: { imp: ImportSummary | undefined; files: ImportFile[] }[] = [];
    for (const f of files) {
      const imp = imports.find((i) => i.started_at <= f.received_at && f.received_at <= i.ended_at);
      const last = out[out.length - 1];
      if (last && last.imp?.id === imp?.id) last.files.push(f);
      else out.push({ imp, files: [f] });
    }
    return out;
  }, [files, imports]);

  const photos = useMemo(() => {
    const seen = new Map<string, Photo>();
    for (const f of files) if (f.photo && !seen.has(f.photo.id)) seen.set(f.photo.id, f.photo);
    return [...seen.values()];
  }, [files]);
  const index = viewing === null ? -1 : photos.findIndex((p) => p.id === viewing);

  if (files.length === 0)
    return (
      <div className="empty">
        <div className="ill">
          <BrandSymbol size={64} />
        </div>
        <h3>{t.photos.emptyTitle}</h3>
        <p>{empty}</p>
      </div>
    );

  return (
    <div className="feed">
      {groups.map(({ imp, files: rows }) => (
        <section key={imp?.id ?? rows[0]!.id} className="feed-group">
          {imp && (
            <Link href={`${journalHref}?open=${imp.id}`} className={`feed-imp${imp.live ? " is-live" : ""}`}>
              <span className="feed-imp-info">
                <span className="feed-imp-when" suppressHydrationWarning>
                  {imp.live ? (
                    <span className="pill pill-live">
                      <span className="dot" />
                      {t.journal.live}
                    </span>
                  ) : (
                    <Icon name="clock" />
                  )}
                  {t.journal.importAt(clock(imp.started_at), imp.live ? null : clock(imp.ended_at))}
                </span>
                <ImportPlace imp={imp} />
                <ImportChips imp={imp} />
              </span>
              <Icon name="chevronRight" className="imp-chev" />
            </Link>
          )}
          <ol className="imp-files feed-files">
            {rows.map((f) => (
              <FileRow key={f.id} file={f} layout="feed" onView={f.photo ? () => setViewing(f.photo!.id) : undefined} />
            ))}
          </ol>
        </section>
      ))}

      {index >= 0 && (
        <PhotoViewer
          photos={photos}
          index={index}
          onIndex={(i) => setViewing(photos[i]!.id)}
          onClose={() => setViewing(null)}
          info={(p) => <PhotoInfo photo={p} />}
        />
      )}
    </div>
  );
}
