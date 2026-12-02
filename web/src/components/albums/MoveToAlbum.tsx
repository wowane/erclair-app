"use client";

import { useRef, useState } from "react";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import type { AlbumSummary } from "@/lib/api/types";
import { toast } from "@/lib/toast";

/** Button + sheet listing the photographer's albums: picking one moves the selected photos into it. */
export function MoveToAlbum({
  albums,
  count,
  onMove,
}: {
  albums: AlbumSummary[];
  count: number;
  onMove: (albumId: string) => Promise<void>;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);

  async function pick(albumId: string) {
    setBusy(true);
    try {
      await onMove(albumId);
    } catch (e) {
      toast.error(e instanceof Error ? e.message : t.errors.generic);
    } finally {
      ref.current?.close();
      setBusy(false);
    }
  }

  return (
    <>
      <button
        type="button"
        id="move-photos"
        className="btn btn-ghost"
        disabled={count === 0}
        onClick={() => ref.current?.showModal()}
      >
        <Icon name="folder" />
        {count ? t.photos.moveN(count) : t.photos.move}
      </button>
      <dialog ref={ref} className="modal" id="move-dialog">
        <div className="body">
          <h2>{t.photos.moveTitle(count)}</h2>
          {albums.length === 0 ? (
            <p className="muted">{t.photos.moveNoAlbums}</p>
          ) : (
            <ul className="album-picker">
              {albums.map((a) => (
                <li key={a.id}>
                  <button type="button" className="btn btn-ghost" disabled={busy} onClick={() => pick(a.id)}>
                    <Icon name="folder" />
                    {a.name}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="actions">
          <button type="button" className="btn btn-ghost" onClick={() => ref.current?.close()} disabled={busy}>
            {t.common.cancel}
          </button>
        </div>
      </dialog>
    </>
  );
}
