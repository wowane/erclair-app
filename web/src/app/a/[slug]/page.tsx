import type { Metadata } from "next";
import { notFound, redirect } from "next/navigation";
import { cache } from "react";
import { GuestDownload } from "@/components/albums/AlbumDownload";
import { SiteFooter } from "@/components/shell/SiteFooter";
import { AutoRefresh } from "@/components/ui/AutoRefresh";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { withLocale } from "@/i18n/server";
import { publicApi } from "@/lib/api/server";
import type { PublicAlbum, PublicPage } from "@/lib/api/types";
import { plural } from "@/lib/format";
import { dayRange, sharePath } from "@/lib/share";
import { Byline } from "./Byline";
import { GuestGallery } from "./GuestGallery";
import { UnlockForm } from "./UnlockForm";

type Props = { params: Promise<{ slug: string }> };

const getAlbum = cache(async (slug: string) => {
  const album = await publicApi<PublicAlbum>(`/albums/${encodeURIComponent(slug)}`);
  if (!album) notFound(); // the album endpoint never answers 401
  return album;
});

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const album = await getAlbum((await params).slug);
  return {
    title: album.name,
    description: t.guest.by(album.photographer),
    // Event photos of private people: never in search engines.
    robots: { index: false, follow: false },
  };
}

const Foot = () => <SiteFooter lead={t.guest.poweredBy} />;

async function SharedAlbumPage({ params }: Props) {
  const { slug } = await params;
  const album = await getAlbum(slug);
  // One canonical address: /a/Mariage-Claire (typed on a phone) becomes /a/mariage-claire.
  if (album.slug !== slug) redirect(sharePath(album.slug));
  const first = album.unlocked ? await publicApi<PublicPage>(`/albums/${album.slug}/photos?limit=60`) : null;

  if (!first)
    return (
      <div className="guest-locked on-brand">
        <main className="guest-lock-card">
          <span className="guest-lock-badge" aria-hidden="true">
            <Icon name="lock" />
          </span>
          <div className="stack" style={{ gap: 6 }}>
            <p className="guest-by">{t.guest.by(album.photographer)}</p>
            <h1>{album.name}</h1>
            <p className="muted">{t.guest.lockedHint}</p>
          </div>
          <UnlockForm slug={album.slug} />
        </main>
        <Foot />
      </div>
    );

  const days = dayRange(album.first_at, album.last_at);
  const cover = album.cover;
  return (
    <div className="guest">
      {album.live && <AutoRefresh />}
      <header className={`guest-hero${cover ? " has-cover" : ""}`}>
        {cover && (
          <img
            className="guest-hero-img"
            src={`/api/public/albums/${album.slug}/photos/${cover.id}/web`}
            alt=""
            fetchPriority="high"
          />
        )}
        <div className="guest-hero-inner">
          <Byline name={album.photographer} profile={album.profile ?? null} />
          <h1>{album.name}</h1>
          <p className="guest-meta" suppressHydrationWarning>
            {album.live && (
              <span className="pill pill-live">
                <span className="dot" />
                {t.guest.live}
              </span>
            )}
            <span>{plural(album.count ?? 0, t.plural.photo)}</span>
            {days && <span>{days}</span>}
          </p>
          {(album.count ?? 0) > 0 && (
            <div className="guest-actions">
              <GuestDownload slug={album.slug} live={Boolean(album.live)} />
            </div>
          )}
        </div>
      </header>

      <main id="photos" className="guest-main">
        {album.live && <p className="guest-live-hint small muted">{t.guest.liveHint}</p>}
        <GuestGallery slug={album.slug} first={first} live={Boolean(album.live)} />
      </main>
      <Foot />
    </div>
  );
}

export default withLocale(SharedAlbumPage);
