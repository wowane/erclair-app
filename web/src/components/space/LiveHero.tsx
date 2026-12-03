"use client";

import { useState } from "react";
import { PhotoImage } from "@/components/photos/PhotoImage";
import { PhotoInfo } from "@/components/photos/PhotoInfo";
import { PhotoViewer } from "@/components/photos/PhotoViewer";
import { t } from "@/i18n";
import type { Space } from "@/lib/api/types";
import { cameraIsLive } from "@/lib/camera";
import { ago, num } from "@/lib/format";

/** The phone's "Direct" screen: a pulse with the photo count, the latest photo big, the next ones below.
 *  Hidden from tablet width up, where the live wall and the dock take over. */
export function LiveHero({ space }: { space: Space }) {
  const [open, setOpen] = useState<string | null>(null);
  const { ftp, photos } = space;
  const [latest, ...older] = photos.recent;
  const live = cameraIsLive(ftp.last_login);
  const index = open === null ? -1 : photos.recent.findIndex((p) => p.id === open);

  return (
    <section className="live-hero" aria-label={t.nav.live}>
      <div className={`pulse${live ? " is-live" : ""}`}>
        <span className="pulse-ring r1" aria-hidden="true" />
        <span className="pulse-ring r2" aria-hidden="true" />
        <div className="pulse-core">
          <strong>{num(photos.count)}</strong>
          <span>{t.space.receivedCount(photos.count)}</span>
        </div>
      </div>
      <p className={`live-status${live ? " is-live" : ""}`} suppressHydrationWarning>
        <span className="dot" aria-hidden="true" />
        {live && ftp.last_login ? t.space.lastSeen(ago(ftp.last_login)) : t.space.dockWaiting}
      </p>

      {latest ? (
        <>
          <button
            type="button"
            className="live-last"
            onClick={() => setOpen(latest.id)}
            aria-label={t.photos.open(latest.name)}
          >
            <PhotoImage photo={latest} />
            <span className="live-last-tag">
              {t.space.latestPhoto} · {latest.name}
            </span>
          </button>
          {older.length > 0 && (
            <ul className="live-thumbs">
              {older.slice(0, 4).map((p) => (
                <li key={p.id}>
                  <button type="button" onClick={() => setOpen(p.id)} aria-label={t.photos.open(p.name)}>
                    <PhotoImage photo={p} />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </>
      ) : (
        <p className="muted live-empty">{t.space.waitingHint}</p>
      )}

      {index >= 0 && (
        <PhotoViewer
          photos={photos.recent}
          index={index}
          onIndex={(i) => setOpen(photos.recent[i]!.id)}
          onClose={() => setOpen(null)}
          info={(p) => <PhotoInfo photo={p} />}
        />
      )}
    </section>
  );
}
