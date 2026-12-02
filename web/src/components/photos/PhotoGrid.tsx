"use client";

import { useRef, useState } from "react";
import { BrandSymbol } from "@/components/brand/BrandMark";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import type { Photo, Space } from "@/lib/api/types";
import { ago, bytes } from "@/lib/format";
import { WALL_SIZE, wallTile } from "@/lib/wall";
import { PhotoImage } from "./PhotoImage";
import { PhotoInfo } from "./PhotoInfo";
import { PhotoViewer } from "./PhotoViewer";

/** Up to this many photos, the gallery's rows stretch to the full width. */
const FEW = 4;

/** Aspect ratio of a tile in the justified gallery, clamped so a panorama or a tall crop cannot break a row. */
const ratio = (p: Photo) => Math.min(2.2, Math.max(0.6, p.width && p.height ? p.width / p.height : 1.5));

/** `recent`: the space's "latest photos" card (newest highlighted).
 *  `wall`: the space's live mosaic, bento tiles (the newest is the big one) once it has enough photos to fill it,
 *  justified rows before that; captions on hover.
 *  `gallery`: justified rows (every photo keeps its shape, a row shares one height, the last row is not stretched), captions on hover only.
 *  Tapping a photo opens the full-screen viewer over the same list, or toggles it while
 *  selecting (`selected` given). `onDelete` adds a delete button to the viewer. */
export function PhotoGrid({
  photos,
  empty,
  variant = "recent",
  selected,
  onToggle,
  onPick,
  onDelete,
}: {
  photos: Photo[];
  empty: string;
  variant?: "recent" | "gallery" | "wall";
  selected?: ReadonlySet<string>;
  onToggle?: (id: string) => void;
  /** Long press on a photo while browsing: start selecting with it (touch only; a computer has the button). */
  onPick?: (id: string) => void;
  onDelete?: (ids: string[]) => Promise<void>;
}) {
  const [open, setOpen] = useState<string | null>(null);
  const highlight = variant === "recent" || variant === "wall";
  // Track the open photo by id: a live refresh can shift indexes while the viewer is open.
  const index = open === null ? -1 : photos.findIndex((p) => p.id === open);
  const selecting = selected !== undefined;

  // Long press (touch): picks the photo; the click that ends the press must then do nothing.
  const press = useRef<{ timer: number | undefined; fired: boolean; x: number; y: number }>({
    timer: undefined,
    fired: false,
    x: 0,
    y: 0,
  });
  const cancelPress = () => window.clearTimeout(press.current.timer);
  const pressProps = (id: string) =>
    onPick && !selecting
      ? {
          onPointerDown: (e: React.PointerEvent) => {
            if (e.pointerType === "mouse") return;
            press.current = {
              timer: window.setTimeout(() => {
                press.current.fired = true;
                navigator.vibrate?.(12);
                onPick(id);
              }, 450),
              fired: false,
              x: e.clientX,
              y: e.clientY,
            };
          },
          onPointerMove: (e: React.PointerEvent) => {
            if (Math.hypot(e.clientX - press.current.x, e.clientY - press.current.y) > 8) cancelPress();
          },
          onPointerUp: cancelPress,
          onPointerCancel: cancelPress,
          onContextMenu: (e: React.MouseEvent) => e.preventDefault(),
        }
      : {};
  /** True once for the click that follows a long press. */
  const afterPress = () => {
    const fired = press.current.fired;
    press.current.fired = false;
    return fired;
  };

  async function deleteOpen(photo: Photo) {
    // Stay in the viewer on the next photo (the previous one at the end of the list).
    const i = photos.findIndex((p) => p.id === photo.id);
    const neighbour = photos[i + 1] ?? photos[i - 1];
    await onDelete!([photo.id]);
    setOpen(neighbour ? neighbour.id : null);
  }

  if (photos.length === 0)
    return (
      <div className="empty">
        <div className="ill">
          <BrandSymbol size={64} />
        </div>
        <h3>{t.photos.emptyTitle}</h3>
        <p>{empty}</p>
      </div>
    );
  // The bento mosaic needs every tile: with fewer photos it would keep empty rows and columns,
  // so the wall falls back to the gallery's justified rows (as tall as its photos need).
  const bento = variant === "wall" && photos.length >= WALL_SIZE;
  const justified = variant === "gallery" || (variant === "wall" && !bento);
  return (
    <>
      <ul
        className={
          bento
            ? "photos photos-wall"
            : justified
              ? `photos photos-gallery${variant === "wall" ? " photos-wall-loose" : ""}${photos.length <= FEW ? " is-few" : ""}`
              : "photos"
        }
        id={variant === "wall" ? "live-wall" : undefined}
      >
        {photos.map((p, i) => (
          <li
            key={p.id}
            style={
              bento
                ? { gridColumn: `span ${wallTile(i).cols}`, gridRow: `span ${wallTile(i).rows}` }
                : justified
                  ? ({ "--ar": ratio(p) } as React.CSSProperties)
                  : undefined
            }
            className={`ph ${p.format}${highlight && i === 0 ? " latest" : ""}${selected?.has(p.id) ? " is-selected" : ""}`}
          >
            {selecting ? (
              <button
                type="button"
                className="ph-open ph-toggle"
                onClick={() => !afterPress() && onToggle?.(p.id)}
                aria-pressed={selected.has(p.id)}
                aria-label={t.photos.selectOne(p.name)}
              >
                <PhotoImage photo={p} />
                <span className="ph-check" aria-hidden="true">
                  <Icon name="check" />
                </span>
              </button>
            ) : (
              <button
                type="button"
                className="ph-open"
                onClick={() => !afterPress() && setOpen(p.id)}
                {...pressProps(p.id)}
                aria-label={t.photos.open(p.name)}
              >
                <PhotoImage photo={p} />
              </button>
            )}
            {highlight && i === 0 && <span className="badge-latest">{t.photos.latestBadge}</span>}
            {!selecting && (
              <a className="dl" href={`/api/photos/${p.id}/file?download=1`} title={t.photos.download(p.name)}>
                <Icon name="download" label={t.photos.download(p.name)} />
              </a>
            )}
            <div className="cap">
              <span className="name">{p.name}</span>
              <span className="meta" suppressHydrationWarning>
                {ago(p.created_at)} · {bytes(p.size_bytes)}
              </span>
            </div>
          </li>
        ))}
      </ul>
      {index >= 0 && (
        <PhotoViewer
          photos={photos}
          index={index}
          onIndex={(i) => setOpen(photos[i]!.id)}
          onClose={() => setOpen(null)}
          info={(p) => <PhotoInfo photo={p} />}
          onDelete={onDelete && deleteOpen}
          saveToGallery
        />
      )}
    </>
  );
}

export function PendingList({ pending }: { pending: Space["pending"] }) {
  if (pending.length === 0) return null;
  return (
    <div className="stack" style={{ gap: 8 }}>
      <p className="small muted">{t.photos.processing(pending.length)}</p>
      <ul className="pending">
        {pending.slice(0, 5).map((f) => (
          <li key={f.path}>
            <span className="spinner" aria-hidden="true" />
            <span className="mono">{f.path}</span>
            <span suppressHydrationWarning>{ago(f.uploaded_at)}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
