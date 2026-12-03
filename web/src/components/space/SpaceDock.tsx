"use client";

import Link from "next/link";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import type { Space } from "@/lib/api/types";
import { cameraIsLive } from "@/lib/camera";
import { num } from "@/lib/format";

/** The desktop's floating bar: is the camera sending, how many photos, and a way to share the live album. */
export function SpaceDock({ space, journalHref }: { space: Space; journalHref: string }) {
  const live = cameraIsLive(space.ftp.last_login);
  const count = space.photos.count;
  const album = space.live_album;

  return (
    <div className="dock-wrap">
      <div className="dock" id="space-dock" role="status">
        <span className={`dock-live${live ? " is-live" : ""}`} suppressHydrationWarning>
          <span className="dot" aria-hidden="true" />
          {live ? t.space.dockLive : t.space.dockWaiting}
        </span>
        <span className="dock-sep" aria-hidden="true" />
        <span className="dock-count">
          <strong>{num(count)}</strong> {t.space.receivedCount(count)}
        </span>
        <span className="dock-sep" aria-hidden="true" />
        <Link href={journalHref} className="dock-link">
          <Icon name="clock" />
          {t.space.dockJournal}
        </Link>
        {album && (
          <Link href={`/albums/${album.id}`} className="btn btn-accent btn-sm">
            <Icon name="share" />
            {t.space.dockShare}
          </Link>
        )}
      </div>
    </div>
  );
}
