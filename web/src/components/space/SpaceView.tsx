import Link from "next/link";
import { ImportFlow } from "@/components/imports/ImportFlow";
import { PendingList, PhotoGrid } from "@/components/photos/PhotoGrid";
import { AutoRefresh } from "@/components/ui/AutoRefresh";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import type { AlbumList, Space } from "@/lib/api/types";
import { ago, bytes, num } from "@/lib/format";
import { WALL_SIZE } from "@/lib/wall";
import { FtpCard } from "./FtpCard";
import { LiveHero } from "./LiveHero";
import { RecentFeed } from "./RecentFeed";
import { SpaceDock } from "./SpaceDock";

/** Shared by "My space" and the admin's per-user page. */
export function SpaceView({
  space,
  rotatePath,
  importPath,
  albums,
  journalHref,
  asAdmin = false,
}: {
  space: Space;
  rotatePath: string;
  importPath: string;
  /** The photographer's albums, to pick the live one (own space only). */
  albums?: AlbumList;
  /** The import log page of this photographer. */
  journalHref: string;
  asAdmin?: boolean;
}) {
  const { photos } = space;
  return (
    <>
      <AutoRefresh />
      {!asAdmin && <LiveHero space={space} />}

      {/* How a photo travels, right under the greeting: the camera's state and the two settings that matter during an event. */}
      <div className={`space-flow${asAdmin ? " keep" : ""}`}>
        <ImportFlow space={space} importPath={importPath} albums={albums} />
      </div>

      <div className="space-grid">
        <div className="stack space-main">
          {photos.recent.length > 0 && (
            <section className="wall-section" aria-labelledby="wall-title">
              <div className="section-head">
                <h2 id="wall-title">{t.space.wall}</h2>
                <span className="muted small" suppressHydrationWarning>
                  {photos.last_at ? ago(photos.last_at) : ""}
                </span>
              </div>
              <PhotoGrid photos={photos.recent.slice(0, WALL_SIZE)} variant="wall" empty="" />
            </section>
          )}

          <section className="card journal-card" aria-labelledby="journal-title">
            <div className="card-head">
              <div>
                <h2 id="journal-title">{t.journal.title}</h2>
                <p className="muted small" style={{ marginTop: 4 }}>
                  {t.journal.cardSubtitle}
                </p>
              </div>
              {space.recent_files.length > 0 && (
                <Link href={journalHref} className="btn btn-ghost btn-sm">
                  <Icon name="clock" />
                  {t.journal.seeAll}
                </Link>
              )}
            </div>
            <dl className="mini-stats">
              <div>
                <dt>{t.stats.received}</dt>
                <dd>{num(photos.count)}</dd>
              </div>
              <div>
                <dt>{t.stats.storage}</dt>
                <dd>{bytes(photos.bytes)}</dd>
              </div>
              <div>
                <dt>{t.stats.latest}</dt>
                <dd suppressHydrationWarning>{photos.last_at ? ago(photos.last_at) : "—"}</dd>
              </div>
              <div>
                <dt>{t.stats.processing}</dt>
                <dd>{space.pending.length}</dd>
              </div>
            </dl>
            <div className="stack journal-body">
              <PendingList pending={space.pending} />
              <RecentFeed
                files={space.recent_files}
                imports={space.imports}
                journalHref={journalHref}
                empty={asAdmin ? t.photos.emptyAdmin : t.photos.emptySelf}
              />
            </div>
          </section>
        </div>

        {/* The camera's settings: a side drawer on wide screens. On a phone they live on the camera tab. */}
        <aside
          className={`stack space-side space-drawer on-dark${asAdmin ? " keep" : ""}`}
          aria-label={t.space.settings}
        >
          <FtpCard space={space} rotatePath={rotatePath} self={!asAdmin} status={false} />
        </aside>
      </div>
      {!asAdmin && <SpaceDock space={space} journalHref={journalHref} />}
    </>
  );
}
