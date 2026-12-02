"use client";

import { useEffect, useRef, useState } from "react";
import { BrandSymbol } from "@/components/brand/BrandMark";
import { useBlur, useImgLoaded } from "@/components/photos/PhotoImage";
import { PhotoInfo } from "@/components/photos/PhotoInfo";
import { PhotoViewer } from "@/components/photos/PhotoViewer";
import { usePagedPhotos } from "@/components/photos/usePagedPhotos";
import { t } from "@/i18n";
import { call } from "@/lib/api/client";
import type { PublicPage, PublicPhoto } from "@/lib/api/types";
import { shotAt } from "@/lib/share";

const FALLBACK_RATIO = 3 / 2;

function ratio(p: PublicPhoto): number {
  return p.width && p.height ? p.width / p.height : FALLBACK_RATIO;
}

/** One tile of the justified grid: keeps the photo's proportions, blurhash until loaded. */
function Tile({ photo, src, onOpen }: { photo: PublicPhoto; src: string; onOpen: () => void }) {
  const blur = useBlur(photo);
  const { loaded, bind } = useImgLoaded();
  return (
    <li style={{ "--ar": ratio(photo).toFixed(4), backgroundImage: blur } as React.CSSProperties}>
      <button type="button" onClick={onOpen} aria-label={t.guest.open(shotAt(photo.taken_at))} suppressHydrationWarning>
        <img src={src} alt="" loading="lazy" decoding="async" className={loaded ? "loaded" : undefined} {...bind} />
      </button>
    </li>
  );
}

/** A shared album for guests: justified rows that respect each photo's shape, infinite scroll,
 *  full-screen viewer with shot details, download of the original JPEG (the web size for a RAW) and "save to the gallery" on phones. */
export function GuestGallery({ slug, first, live }: { slug: string; first: PublicPage; live: boolean }) {
  const base = `/api/public/albums/${slug}/photos`;
  const { photos, hasMore, loading, more } = usePagedPhotos(first, (cursor) =>
    call<PublicPage>("GET", `/public/albums/${slug}/photos?cursor=${encodeURIComponent(cursor)}`),
  );
  const [open, setOpen] = useState<string | null>(null);
  const index = open === null ? -1 : photos.findIndex((p) => p.id === open);
  const sentinel = useRef<HTMLDivElement>(null);
  const moreRef = useRef(more);
  moreRef.current = more;

  // Load the next page before the guest reaches the bottom.
  useEffect(() => {
    const el = sentinel.current;
    if (!el || !hasMore) return;
    const io = new IntersectionObserver((entries) => entries[0]?.isIntersecting && moreRef.current(), {
      rootMargin: "1200px 0px",
    });
    io.observe(el);
    return () => io.disconnect();
  }, [hasMore, photos.length]);

  if (photos.length === 0)
    return (
      <div className="empty">
        <div className="ill">
          <BrandSymbol size={64} />
        </div>
        <h3>{t.guest.empty}</h3>
        <p>{live ? t.guest.emptyLive : t.guest.emptyText}</p>
      </div>
    );

  return (
    <>
      <ul className="jgrid">
        {photos.map((p) => (
          <Tile key={p.id} photo={p} src={`${base}/${p.id}/thumb`} onOpen={() => setOpen(p.id)} />
        ))}
      </ul>
      {hasMore && (
        <div ref={sentinel} className="guest-more">
          <button type="button" className="btn btn-ghost" onClick={more} disabled={loading}>
            {loading && <span className="spinner" />}
            {loading ? t.guest.loading : t.guest.showMore}
          </button>
        </div>
      )}
      {index >= 0 && (
        <PhotoViewer
          photos={photos}
          index={index}
          onIndex={(i) => setOpen(photos[i]!.id)}
          onClose={() => setOpen(null)}
          src={(p) => `${base}/${p.id}/web`}
          // A RAW never reaches guests: they download its web-size JPEG.
          download={(p) => (p.format === "jpeg" ? `${base}/${p.id}/file?download=1` : `${base}/${p.id}/web?download=1`)}
          downloadLabel={t.guest.download}
          info={(p) => <PhotoInfo photo={p} />}
          saveToGallery
          original={(p) => `${base}/${p.id}/original`}
          full={(p) => `${base}/${p.id}/file`}
          caption={(p) => shotAt(p.taken_at)}
        />
      )}
    </>
  );
}
