"use client";

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { ConfirmButton } from "@/components/ui/ConfirmButton";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import type { Photo, PublicPhoto } from "@/lib/api/types";
import { FORMAT_LABEL } from "@/lib/format";
import {
  addSample,
  COMMIT_SHARE,
  confirming,
  DISMISS,
  DISMISS_FLICK,
  EASE,
  FLICK,
  REVEAL,
  reducedMotion,
  rubber,
  type Sample,
  SHEET_CLOSE,
  SHEET_FLICK,
  SLOP,
  speed,
  wide,
  zoomed,
} from "@/lib/gestures";
import { canSaveToGallery, savable } from "@/lib/save";
import { useBlur } from "./PhotoImage";
import { SaveToGallery } from "./SaveToGallery";
import { useSheetDrag } from "./useSheetDrag";
import { useZoom } from "./useZoom";
import { ZoomControls } from "./ZoomControls";

/** Gap between two photos while dragging, like a contact sheet. */
const GAP = 24;
/** Photos warmed (fetched and decoded) on each side, beyond the two neighbours kept in the track. */
const WARM = 3;

/** What the viewer needs: the private gallery passes full `Photo`s, shared albums `PublicPhoto`s. */
export type ViewerPhoto = PublicPhoto & Partial<Pick<Photo, "status">>;

const ownerSrc = (p: ViewerPhoto) => `/api/photos/${p.id}/web`;
const ownerDownload = (p: ViewerPhoto) => `/api/photos/${p.id}/file?download=1`;
const ownerFull = (p: ViewerPhoto) => `/api/photos/${p.id}/file`;

/** A touch on the stage: where it started, where the track was then, and its recent positions (for the speed). */
type Drag = {
  x: number;
  y: number;
  base: number;
  dx: number;
  dy: number;
  axis: "x" | "y" | null;
  samples: Sample[];
};

/** Full-screen viewer over a list of photos: arrows / swipe to browse, Esc to close, download.
 *  Defaults to the photographer's own photos (original download); guests pass their own URLs.
 *
 *  A photo zooms in place (`useZoom`); while it does, gestures move it instead of browsing.
 *
 *  Browsing is a three-slot track (previous, current, next) that follows the finger on the compositor
 *  (`translate3d`, no React render while dragging). The neighbours are real, already decoded `<img>`s
 *  keyed by photo, so a swipe lands on a photo that is already painted: committing only moves DOM nodes. */
export function PhotoViewer<P extends ViewerPhoto>({
  photos,
  index,
  onIndex,
  onClose,
  src = ownerSrc,
  download = ownerDownload,
  downloadLabel = t.viewer.download,
  caption = (p) => p.name,
  info,
  onDelete,
  saveToGallery = false,
  original,
  full = ownerFull,
}: {
  photos: P[];
  index: number;
  onIndex: (i: number) => void;
  onClose: () => void;
  src?: (p: P) => string;
  download?: (p: P) => string;
  downloadLabel?: string;
  caption?: (p: P) => string;
  /** Details sheet behind the (i) button; no button without it. */
  info?: (p: P) => React.ReactNode;
  /** Permanent deletion behind a confirmation; no button without it. */
  onDelete?: (p: P) => Promise<void>;
  /** "Save to the gallery" button: it saves the original. */
  saveToGallery?: boolean;
  /** Where the original streams from (same origin); the photographer's own photos by default. */
  original?: (p: P) => string;
  /** The original JPEG as an image, fetched to sharpen a zoomed photo (never asked for a RAW). */
  full?: (p: P) => string;
}) {
  const track = useRef<HTMLDivElement>(null);
  // A phone's JPEG is saved to the gallery: its plain download would be a duplicate (RAW keeps it).
  const [phone, setPhone] = useState(false);
  useEffect(() => setPhone(canSaveToGallery()), []);
  const drag = useRef<Drag | null>(null);
  // A slide is animating towards a neighbour: further gestures and arrows wait for it.
  const settling = useRef(false);
  // Cancels the slide in flight: closing the viewer mid-animation must not browse (and reopen it).
  const cancelSlide = useRef<(() => void) | null>(null);
  // The last gesture moved the track: the click that follows it must not close the viewer.
  const dragged = useRef(false);
  const warm = useRef(new Map<string, HTMLImageElement>());
  // Live galleries keep receiving photos: a slide lands on a photo, wherever it now sits in the list.
  const latest = useRef(photos);
  // Wide screens open the details panel straight away (the viewer only mounts after a click, never on the server).
  const [showInfo, setShowInfo] = useState(false);
  const sheet = useSheetDrag(showInfo, index, () => setShowInfo(false));
  const photo = photos[index]!;
  const has = (i: number) => i >= 0 && i < photos.length;
  const isJpeg = photo.format === "jpeg";
  const zoom = useZoom({
    id: photo.id,
    pixels: isJpeg ? photo.width : null,
    fullSrc: isJpeg && photo.has_thumb ? full(photo) : undefined,
    busy: () => settling.current || confirming() || zoomed(),
    // The details sheet would cover what is being looked at; beside the photo, they stay.
    onZoom: () => {
      if (!wide()) setShowInfo(false);
    },
  });
  const { dialog: ref, stage } = zoom;
  const close = () => ref.current?.close();

  const setX = (x: number, ms = 0) => {
    const el = track.current;
    if (!el) return;
    el.style.transition = ms ? `transform ${ms}ms ${EASE}` : "none";
    el.style.transform = x ? `translate3d(${x}px, 0, 0)` : "";
  };
  const step = () => (track.current?.clientWidth ?? window.innerWidth) + GAP;
  /** Where the track is right now, mid-animation included. */
  const offset = () => {
    const transform = track.current ? getComputedStyle(track.current).transform : "none";
    return transform === "none" ? 0 : new DOMMatrixReadOnly(transform).m41;
  };

  useLayoutEffect(() => {
    latest.current = photos;
  });

  // The new photo is in the middle slot: drop the offset in the same frame, before paint.
  useLayoutEffect(() => {
    setX(0);
    settling.current = false;
    cancelSlide.current = null;
  }, [index]);
  useEffect(() => () => cancelSlide.current?.(), []);

  /** Slide to the neighbour (`dir` = +1 next, -1 previous), from wherever the track is, then commit. */
  const slide = useCallback(
    (dir: 1 | -1, velocity = 0) => {
      const target = index + dir;
      if (!has(target) || settling.current) return;
      const el = track.current;
      if (!el || reducedMotion()) return onIndex(target);
      settling.current = true;
      const id = photos[target]!.id;
      const remaining = Math.abs(-dir * step() - offset());
      // A flick finishes at the finger's speed, a slow release or a key press glides.
      const ms = Math.round(Math.min(320, Math.max(160, remaining / Math.max(Math.abs(velocity), 1.1))));
      let timer = 0;
      const stop = () => {
        el.removeEventListener("transitionend", finish);
        window.clearTimeout(timer);
        cancelSlide.current = null;
      };
      function finish() {
        if (cancelSlide.current !== stop) return;
        stop();
        const i = latest.current.findIndex((p) => p.id === id);
        if (i >= 0) return onIndex(i);
        settling.current = false; // deleted meanwhile: stay put
        setX(0, 220);
      }
      cancelSlide.current = stop;
      el.addEventListener("transitionend", finish);
      timer = window.setTimeout(finish, ms + 80); // no transitionend when there was nothing left to move
      setX(-dir * step(), ms);
    },
    [index, onIndex, photos],
  );

  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
    // showModal() focuses the first button (the info toggle), which then wears a focus ring on open.
    dialog?.focus({ preventScroll: true });
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (confirming() || zoom.onKey(e)) return;
      if (e.key === "ArrowLeft") slide(-1);
      if (e.key === "ArrowRight") slide(1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [slide, zoom.onKey]);

  // Warm the photos just beyond the neighbours: fetched and decoded off the main thread, so a run of
  // swipes never waits on the network. Kept alive while in range, released once browsed away from.
  useEffect(() => {
    const keep = new Set<string>();
    for (let d = -WARM - 1; d <= WARM + 1; d++) {
      const i = index + d;
      if (Math.abs(d) < 2 || !has(i) || !photos[i]!.has_thumb) continue;
      const url = src(photos[i]!);
      keep.add(url);
      if (warm.current.has(url)) continue;
      const img = new Image();
      img.decoding = "async";
      img.fetchPriority = "low";
      img.src = url;
      img.decode().catch(() => {});
      warm.current.set(url, img);
    }
    for (const url of warm.current.keys()) if (!keep.has(url)) warm.current.delete(url);
  }, [index, photos]);

  function onPointerDown(e: React.PointerEvent) {
    if (zoom.onPointerDown(e)) {
      // The zoom takes over (a second finger, or a zoomed photo): a swipe under way is let go.
      if (drag.current?.axis) {
        setX(0, 220);
        pull(0, 260);
      }
      drag.current = null;
      dragged.current = true;
      return;
    }
    dragged.current = false;
    // Touch and pen only: a mouse browses with the arrows and clicks the backdrop to close.
    if (e.pointerType === "mouse" || !e.isPrimary || settling.current || confirming() || zoomed()) return;
    // Caught during a spring back: carry on from where the track is, without a jump.
    const base = offset();
    drag.current = {
      x: e.clientX,
      y: e.clientY,
      base,
      dx: base,
      dy: 0,
      axis: null,
      samples: [[e.timeStamp, e.clientX, e.clientY]],
    };
  }

  function onPointerMove(e: React.PointerEvent) {
    if (zoom.onPointerMove(e)) return;
    const d = drag.current;
    if (!d) return;
    const dx = d.base + e.clientX - d.x;
    const dy = e.clientY - d.y;
    if (d.axis === null) {
      const moved = dx - d.base;
      if (Math.hypot(moved, dy) < SLOP) return;
      d.axis = Math.abs(moved) > Math.abs(dy) ? "x" : "y";
      dragged.current = true;
      // Keep the gesture when the finger leaves the stage (over the bar or past the edge).
      try {
        e.currentTarget.setPointerCapture(e.pointerId);
      } catch {
        // The pointer is already gone: the up / cancel event ends the drag anyway.
      }
    }
    addSample(d.samples, [e.timeStamp, e.clientX, e.clientY]);
    if (d.axis === "y") {
      d.dy = dy;
      pull(dy);
      return;
    }
    const edge = (dx > 0 && !has(index - 1)) || (dx < 0 && !has(index + 1));
    d.dx = edge ? rubber(dx, step()) : dx;
    setX(d.dx);
  }

  /** The stage follows a vertical pull: down shrinks it and fades the backdrop (it is going away),
   *  up only leans (the details are coming). The details sheet, when open, takes the pull instead. */
  function pull(dy: number, ms = 0) {
    const el = stage.current;
    const dialog = ref.current;
    if (!el || !dialog) return;
    const closing = dy > 0 && !(showInfo && !wide());
    const p = closing ? Math.min(dy / (window.innerHeight * 0.6), 1) : 0;
    const y = closing ? dy : dy * 0.2;
    el.style.transition = ms ? `transform ${ms}ms ${EASE}` : "none";
    el.style.transform = y ? `translate3d(0, ${y}px, 0) scale(${1 - p * 0.25})` : "";
    dialog.style.setProperty("--fade", String(1 - p));
    // Once per pull (no mutation when the state holds): the document goes back to the page colour (photos.css).
    dialog.toggleAttribute("data-leaving", p > 0);
    dialog.style.setProperty("--chrome", String(Math.max(0, 1 - p * 2)));
  }

  function onPointerEnd(e: React.PointerEvent) {
    if (zoom.onPointerEnd(e)) return;
    const d = drag.current;
    drag.current = null;
    if (!d?.axis) return;
    const up = e.type === "pointerup";
    if (d.axis === "y") {
      const v = speed(d.samples, e.timeStamp, 2);
      if (up && d.dy > 0 && showInfo && !wide()) {
        if (d.dy > SHEET_CLOSE || v > SHEET_FLICK) setShowInfo(false);
      } else if (up && d.dy > 0 && (d.dy > DISMISS || v > DISMISS_FLICK)) {
        if (reducedMotion()) return close();
        pull(window.innerHeight, 200);
        ref.current?.style.setProperty("--fade", "0");
        window.setTimeout(close, 190);
        return;
      } else if (up && d.dy < 0 && info && !showInfo && (d.dy < -REVEAL || v < -SHEET_FLICK)) {
        setShowInfo(true);
      }
      return pull(0, 260);
    }
    const v = speed(d.samples, e.timeStamp, 1);
    const dir = d.dx < 0 ? 1 : -1;
    const far = Math.abs(d.dx) > step() * COMMIT_SHARE;
    const flick = Math.abs(v) > FLICK && Math.sign(v) === Math.sign(d.dx);
    if (up && (far || flick) && has(index + dir)) slide(dir, v);
    else setX(0, 220);
  }

  // The track: previous, current and next, each keyed by photo so a committed swipe reuses its <img>.
  const slots = [-1, 0, 1].filter((d) => has(index + d));

  return (
    <dialog
      ref={ref}
      className="viewer"
      tabIndex={-1}
      aria-label={t.viewer.label}
      // React propagates `close` up the tree: ignore the delete confirmation's (a nested <dialog>),
      // or confirming or cancelling it would close the viewer too.
      onClose={(e) => e.target === e.currentTarget && onClose()}
      onClick={(e) => e.target === e.currentTarget && close()}
    >
      <header className="viewer-bar">
        <span className="viewer-pos">{t.viewer.position(index + 1, photos.length)}</span>
        <span className="viewer-name" suppressHydrationWarning>
          {caption(photo)}
        </span>
        {info && (
          <button
            type="button"
            className="viewer-btn"
            aria-pressed={showInfo}
            onClick={() => setShowInfo((v) => !v)}
            title={t.viewer.info}
          >
            <Icon name="aperture" label={t.viewer.info} />
          </button>
        )}
        {onDelete && (
          // No `key` per photo: remounting this button (a button plus its own <dialog>) left the previous
          // photo's copies behind in the bar. The confirmation is modal, so nothing can browse under it
          // (see `confirming`), and `onDelete` always receives the photo on screen.
          <ConfirmButton
            id="viewer-delete"
            className="viewer-btn"
            icon="trash"
            label={t.photos.delete}
            title={t.photos.deleteTitle(1)}
            body={t.photos.deleteBody(1)}
            confirmLabel={t.photos.delete}
            danger
            onConfirm={() => onDelete(photo)}
          />
        )}
        {saveToGallery && photo.format && (
          <SaveToGallery
            key={photo.id}
            id="viewer-save"
            photos={[{ id: photo.id, name: photo.name, format: photo.format, url: original?.(photo) }]}
            className="viewer-btn"
            iconOnly
          />
        )}
        {!(saveToGallery && phone && photo.format && savable({ format: photo.format })) && (
          <a className="viewer-btn" href={download(photo)} title={downloadLabel}>
            <Icon name="download" label={downloadLabel} />
          </a>
        )}
        <button type="button" className="viewer-btn" onClick={close} title={t.viewer.close}>
          <Icon name="close" label={t.viewer.close} />
        </button>
      </header>

      <div
        ref={stage}
        className="viewer-stage"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerEnd}
        onPointerCancel={onPointerEnd}
      >
        <div ref={track} className="viewer-track">
          {slots.map((d) => {
            const p = photos[index + d]!;
            return (
              <div
                key={p.id}
                className={d === 0 ? "viewer-slide is-current" : "viewer-slide"}
                style={{ "--slot": d } as React.CSSProperties}
                aria-hidden={d !== 0 || undefined}
                inert={d !== 0}
                onClick={(e) => {
                  if (e.target === e.currentTarget && !dragged.current && !zoom.zoomed()) close();
                  dragged.current = false;
                }}
              >
                <Frame photo={p} src={src(p)} current={d === 0} />
              </div>
            );
          })}
        </div>
        {has(index - 1) && (
          <button type="button" className="viewer-nav prev" onClick={() => slide(-1)} title={t.viewer.previous}>
            <Icon name="chevronLeft" label={t.viewer.previous} />
          </button>
        )}
        {has(index + 1) && (
          <button type="button" className="viewer-nav next" onClick={() => slide(1)} title={t.viewer.next}>
            <Icon name="chevronRight" label={t.viewer.next} />
          </button>
        )}
        {photo.has_thumb && (
          <ZoomControls ref={zoom.controls} onIn={zoom.zoomIn} onOut={zoom.zoomOut} onReset={zoom.reset} />
        )}
      </div>

      {info && showInfo && (
        <div ref={sheet.ref} className="viewer-sheet" {...sheet.handlers}>
          {info(photo)}
        </div>
      )}
    </dialog>
  );
}

function Frame({ photo, src, current }: { photo: ViewerPhoto; src: string; current: boolean }) {
  const blur = useBlur(photo);
  if (!photo.has_thumb)
    return (
      <div className="viewer-empty">
        <strong>{photo.format && FORMAT_LABEL[photo.format]}</strong>
        <p>{photo.status === "processing" ? t.photos.previewProcessing : t.viewer.noPreview}</p>
      </div>
    );
  const thumb = src.endsWith("/web") ? `url(${src.slice(0, -4)}/thumb)` : undefined;
  const ratio = photo.width && photo.height ? `${photo.width} / ${photo.height}` : undefined;
  return (
    <img
      className="viewer-img"
      src={src}
      alt={photo.name}
      draggable={false}
      decoding="async"
      // The photo on screen first; its neighbours right after, before the finger gets there.
      fetchPriority={current ? "high" : "low"}
      // Under the full size: the thumbnail the gallery already fetched (cached), over the blurhash.
      style={{ aspectRatio: ratio, backgroundImage: [thumb, blur].filter(Boolean).join(", ") || undefined }}
    />
  );
}
