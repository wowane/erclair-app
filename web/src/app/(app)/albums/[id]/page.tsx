import Link from "next/link";
import { AlbumDownload } from "@/components/albums/AlbumDownload";
import { AlbumActions } from "@/components/albums/AlbumForms";
import { AlbumGallery } from "@/components/albums/AlbumGallery";
import { SelectButton, SelectionProvider } from "@/components/photos/Selection";
import { AutoRefresh } from "@/components/ui/AutoRefresh";
import { BackButton } from "@/components/ui/BackButton";
import { EdgeSwipeBack } from "@/components/ui/EdgeSwipeBack";
import { Icon } from "@/components/ui/Icon";
import { PageTransition } from "@/components/ui/PageTransition";
import { t } from "@/i18n";
import { pageTitle, withLocale } from "@/i18n/server";
import { api } from "@/lib/api/server";
import type { AlbumList, AlbumPage } from "@/lib/api/types";
import { ago, plural } from "@/lib/format";

export const generateMetadata = pageTitle(() => t.albums.title);

async function AlbumDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const page = await api<AlbumPage>(`/me/albums/${id}`);
  const { album, live_album_id } = page;
  const roll = album.id === "roll";
  // The page receiving new photos right now refreshes itself; others stay still (saves mobile data).
  const receiving = roll ? live_album_id === null : Boolean(album.live);
  const albums = roll || (live_album_id && !album.live) ? (await api<AlbumList>("/me/albums")).albums : [];
  const liveName = live_album_id && !album.live ? (albums.find((a) => a.id === live_album_id)?.name ?? null) : null;

  return (
    <PageTransition>
      <main className="page">
        <SelectionProvider>
          {receiving && <AutoRefresh />}
          <EdgeSwipeBack href="/albums" />
          <div>
            <div className="page-head">
              <div style={{ minWidth: 0 }}>
                <div className="row" style={{ gap: 12 }}>
                  <BackButton href="/albums" label={t.albums.back} />
                  <h1 style={{ overflowWrap: "anywhere" }}>{roll ? t.albums.roll : album.name}</h1>
                  {receiving && (
                    <span className="pill pill-live">
                      <span className="dot" />
                      {t.albums.live}
                    </span>
                  )}
                </div>
                <p className="lede" suppressHydrationWarning>
                  {roll ? `${t.albums.rollHint} ` : ""}
                  {plural(album.count, t.plural.photo)}
                  {album.last_at && ` · ${t.albums.lastPhoto(ago(album.last_at))}`}
                </p>
              </div>
              <div className="row album-head-actions">
                {album.count > 0 && <SelectButton />}
                {/* The camera roll never stops changing: no .zip there (move photos to an album to take them home). */}
                {!roll && album.count > 0 && <AlbumDownload albumId={id} live={receiving} />}
                {roll ? (
                  <Link href="/space/imports" className="btn btn-ghost">
                    <Icon name="clock" />
                    {t.journal.open}
                  </Link>
                ) : (
                  <AlbumActions album={album} liveName={liveName} />
                )}
              </div>
            </div>
          </div>

          <AlbumGallery
            albumId={id}
            first={page}
            empty={receiving ? t.albums.emptyLive : roll ? t.albums.emptyRoll : t.albums.emptyPhotos}
            deletable={roll}
            albums={albums}
          />
        </SelectionProvider>
      </main>
    </PageTransition>
  );
}

export default withLocale(AlbumDetail);
