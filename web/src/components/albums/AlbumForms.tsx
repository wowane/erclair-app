"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { ConfirmButton } from "@/components/ui/ConfirmButton";
import { Icon } from "@/components/ui/Icon";
import { MoreMenu } from "@/components/ui/MoreMenu";
import { t } from "@/i18n";
import { call, messageOf } from "@/lib/api/client";
import type { AlbumSummary } from "@/lib/api/types";
import { AlbumShare } from "./AlbumShare";

function useDialog() {
  const ref = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      ref.current?.close();
    } catch (e) {
      setError(messageOf(e));
    } finally {
      setBusy(false);
    }
  }
  return { ref, busy, error, setError, run, open: () => ref.current?.showModal() };
}

function DialogError({ error }: { error: string | null }) {
  if (!error) return null;
  return (
    <p className="alert" role="alert">
      <Icon name="alert" />
      {error}
    </p>
  );
}

export function NewAlbumButton({ hasLive }: { hasLive: boolean }) {
  const router = useRouter();
  const d = useDialog();
  const [name, setName] = useState("");
  const [live, setLive] = useState(true);

  function submit(e: React.FormEvent) {
    e.preventDefault();
    d.run(async () => {
      const album = await call<AlbumSummary>("POST", "/me/albums", { name, live });
      router.push(`/albums/${album.id}`);
    });
  }

  return (
    <>
      <button type="button" className="btn fab" id="new-album" onClick={d.open} title={t.albums.newButton}>
        <Icon name="plus" />
        <span className="btn-label">{t.albums.newButton}</span>
      </button>
      <dialog ref={d.ref} className="modal" onClose={() => d.setError(null)}>
        <form onSubmit={submit}>
          <div className="body">
            <h2>{t.albums.newTitle}</h2>
            <div className="field">
              <label htmlFor="album-name">{t.albums.name}</label>
              <input
                id="album-name"
                className="input"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder={t.albums.namePlaceholder}
                maxLength={120}
                minLength={2}
                required
                autoFocus
              />
            </div>
            <label className="check">
              <input type="checkbox" checked={live} onChange={(e) => setLive(e.target.checked)} />
              <span>
                {t.albums.goLive}
                {hasLive && <span className="hint">{t.albums.goLiveHint}</span>}
              </span>
            </label>
            <DialogError error={d.error} />
          </div>
          <div className="actions">
            <button type="button" className="btn btn-ghost" onClick={() => d.ref.current?.close()} disabled={d.busy}>
              {t.common.cancel}
            </button>
            <button type="submit" className="btn" disabled={d.busy}>
              {d.busy && <span className="spinner" />}
              {t.albums.create}
            </button>
          </div>
        </form>
      </dialog>
    </>
  );
}

/** Live toggle, rename and delete for one album. */
export function AlbumActions({ album, liveName }: { album: AlbumSummary; liveName: string | null }) {
  const router = useRouter();
  const d = useDialog();
  const [name, setName] = useState(album.name ?? "");

  async function setLive(on: boolean) {
    await call("PUT", "/me/live-album", { album_id: on ? album.id : null });
    router.refresh();
  }

  function rename(e: React.FormEvent) {
    e.preventDefault();
    d.run(async () => {
      await call("PATCH", `/me/albums/${album.id}`, { name });
      router.refresh();
    });
  }

  async function remove() {
    await call("DELETE", `/me/albums/${album.id}`);
    router.push("/albums");
    router.refresh();
  }

  return (
    <div className="row album-actions">
      <AlbumShare album={album} />
      {album.live ? (
        <ConfirmButton
          className="btn btn-ghost btn-sm"
          icon="pause"
          title={t.albums.stopLiveTitle}
          body={t.albums.stopLiveBody}
          confirmLabel={t.albums.stopLive}
          onConfirm={() => setLive(false)}
        >
          {t.albums.stopLive}
        </ConfirmButton>
      ) : (
        <ConfirmButton
          className="btn btn-sm"
          icon="play"
          title={t.albums.startLiveTitle}
          body={t.albums.startLiveBody(liveName)}
          confirmLabel={t.albums.startLive}
          onConfirm={() => setLive(true)}
        >
          {t.albums.startLive}
        </ConfirmButton>
      )}
      {/* Rare actions, and the destructive one, away from the ones used during an event. */}
      <MoreMenu id="album-more" label={t.albums.more}>
        <button type="button" id="album-rename-open" className="menu-item" onClick={d.open}>
          <Icon name="edit" />
          {t.albums.rename}
        </button>
        <ConfirmButton
          className="menu-item is-danger"
          id="album-delete"
          icon="trash"
          title={t.albums.deleteTitle}
          body={t.albums.deleteBody}
          confirmLabel={t.albums.delete}
          danger
          onConfirm={remove}
        >
          {t.albums.delete}
        </ConfirmButton>
      </MoreMenu>

      <dialog ref={d.ref} className="modal" onClose={() => d.setError(null)}>
        <form onSubmit={rename}>
          <div className="body">
            <h2>{t.albums.renameTitle}</h2>
            <div className="field">
              <label htmlFor="album-rename">{t.albums.name}</label>
              <input
                id="album-rename"
                className="input"
                value={name}
                onChange={(e) => setName(e.target.value)}
                maxLength={120}
                minLength={2}
                required
              />
            </div>
            <DialogError error={d.error} />
          </div>
          <div className="actions">
            <button type="button" className="btn btn-ghost" onClick={() => d.ref.current?.close()} disabled={d.busy}>
              {t.common.cancel}
            </button>
            <button type="submit" className="btn" disabled={d.busy}>
              {d.busy && <span className="spinner" />}
              {t.albums.save}
            </button>
          </div>
        </form>
      </dialog>
    </div>
  );
}
