"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { PhotoGrid } from "@/components/photos/PhotoGrid";
import { SaveToGallery } from "@/components/photos/SaveToGallery";
import { useSelection } from "@/components/photos/Selection";
import { usePagedPhotos } from "@/components/photos/usePagedPhotos";
import { ConfirmButton } from "@/components/ui/ConfirmButton";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { call } from "@/lib/api/client";
import type { AlbumPage, AlbumSummary } from "@/lib/api/types";
import { MoveToAlbum } from "./MoveToAlbum";

/** An album's photos, newest capture first, older pages on demand.
 *  `deletable`: photos can be selected, moved to an album or deleted for good (the camera roll). */
export function AlbumGallery({
  albumId,
  first,
  empty,
  deletable = false,
  albums = [],
}: {
  albumId: string;
  first: AlbumPage;
  empty: string;
  deletable?: boolean;
  /** Albums the camera roll's selection can be moved into. */
  albums?: AlbumSummary[];
}) {
  const router = useRouter();
  const { photos, hasMore, loading, more, remove } = usePagedPhotos(first, (cursor) =>
    call<AlbumPage>("GET", `/me/albums/${albumId}?cursor=${encodeURIComponent(cursor)}`),
  );
  const { selected, setSelected } = useSelection();
  // A photo deleted elsewhere (or by a live refresh) cannot stay selected.
  const picked = selected && photos.filter((p) => selected.has(p.id)).map((p) => p.id);
  const allPicked = picked !== null && picked.length === photos.length;

  // Escape leaves the selection (unless a dialog, which owns Escape, is open).
  const selecting = selected !== null;
  useEffect(() => {
    if (!selecting) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !document.querySelector("dialog[open]")) setSelected(null);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [selecting, setSelected]);

  async function deletePhotos(ids: string[]) {
    await call("POST", "/me/photos/delete", { ids });
    remove(ids);
    router.refresh(); // counts, cover, server page
  }

  async function movePhotos(ids: string[], targetId: string) {
    await call("POST", `/me/albums/${targetId}/photos/add`, { ids });
    remove(ids);
    setSelected(null);
    router.refresh();
  }

  async function removePhotos(ids: string[]) {
    await call("POST", `/me/albums/${albumId}/photos/remove`, { ids });
    remove(ids);
    router.refresh();
  }

  function toggle(id: string) {
    const next = new Set(selected);
    if (!next.delete(id)) next.add(id);
    setSelected(next);
  }

  return (
    <>
      {picked !== null && (
        <>
          <div className="select-bar" id="gallery-bar" role="toolbar" aria-label={t.photos.select}>
            <button
              type="button"
              className="btn btn-ghost btn-icon"
              id="select-cancel"
              title={t.common.cancel}
              onClick={() => setSelected(null)}
            >
              <Icon name="close" label={t.common.cancel} />
            </button>
            <span className="select-count" aria-live="polite">
              {picked.length ? t.photos.selected(picked.length) : t.photos.selectHint}
            </span>
            <button
              type="button"
              className="btn btn-ghost btn-sm"
              id="select-all"
              onClick={() => setSelected(allPicked ? new Set() : new Set(photos.map((p) => p.id)))}
            >
              {allPicked ? t.photos.selectNone : t.photos.selectAll}
            </button>
          </div>
          <div className="select-actions">
            <SaveToGallery
              id="save-photos"
              className="btn btn-accent"
              disabled={picked.length === 0}
              photos={photos.filter((p) => picked.includes(p.id))}
            />
            {!deletable && (
              <ConfirmButton
                id="remove-photos"
                className="btn btn-ghost"
                icon="folder"
                disabled={picked.length === 0}
                title={t.photos.removeTitle(picked.length)}
                body={t.photos.removeBody(picked.length)}
                confirmLabel={t.photos.remove}
                onConfirm={async () => {
                  await removePhotos(picked);
                  setSelected(null);
                }}
              >
                {picked.length ? t.photos.removeN(picked.length) : t.photos.remove}
              </ConfirmButton>
            )}
            {deletable && (
              <MoveToAlbum albums={albums} count={picked.length} onMove={(target) => movePhotos(picked, target)} />
            )}
            {deletable && (
              <ConfirmButton
                id="delete-photos"
                className="btn btn-danger"
                icon="trash"
                disabled={picked.length === 0}
                title={t.photos.deleteTitle(picked.length)}
                body={t.photos.deleteBody(picked.length)}
                confirmLabel={t.photos.delete}
                danger
                onConfirm={async () => {
                  await deletePhotos(picked);
                  setSelected(null);
                }}
              >
                {picked.length ? t.photos.deleteN(picked.length) : t.photos.delete}
              </ConfirmButton>
            )}
          </div>
        </>
      )}
      <PhotoGrid
        photos={photos}
        variant="gallery"
        empty={empty}
        selected={picked ? new Set(picked) : undefined}
        onToggle={toggle}
        onPick={(id) => setSelected(new Set([id]))}
        onDelete={deletable ? deletePhotos : undefined}
      />
      {hasMore && (
        <div style={{ display: "flex", justifyContent: "center" }}>
          <button type="button" className="btn btn-ghost" onClick={more} disabled={loading}>
            {loading ? t.albums.loadingMore : t.albums.showMore}
          </button>
        </div>
      )}
    </>
  );
}
