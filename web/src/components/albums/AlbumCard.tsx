import Link from "next/link";
import { PhotoImage } from "@/components/photos/PhotoImage";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import type { AlbumSummary } from "@/lib/api/types";
import { ago, plural } from "@/lib/format";
import { GO_NEXT } from "@/lib/transitions";

export function AlbumCard({ album }: { album: AlbumSummary }) {
  const roll = album.id === "roll";
  return (
    <li>
      <Link
        href={`/albums/${album.id}`}
        transitionTypes={[GO_NEXT]}
        className={`album-card${album.live ? " is-live" : ""}`}
      >
        <div className={`album-cover ${album.cover?.format ?? ""}`}>
          {album.cover ? (
            <PhotoImage photo={album.cover} />
          ) : (
            <div className="album-cover-empty" aria-hidden="true">
              <Icon name={roll ? "camera" : "image"} />
            </div>
          )}
          {album.live && (
            <span className="pill pill-live album-live">
              <span className="dot" />
              {t.albums.live}
            </span>
          )}
          <div className="album-meta">
            <strong>{roll ? t.albums.roll : album.name}</strong>
            <span className="small" suppressHydrationWarning>
              {plural(album.count, t.plural.photo)}
              {album.last_at && <span className="album-last"> · {t.albums.lastPhoto(ago(album.last_at))}</span>}
            </span>
          </div>
          {album.share && (
            <span className="pill album-shared" title={album.share.protected ? t.share.protectedBy : t.share.public}>
              <Icon name={album.share.protected ? "lock" : "link"} />
              {t.albums.shared}
            </span>
          )}
        </div>
      </Link>
    </li>
  );
}
