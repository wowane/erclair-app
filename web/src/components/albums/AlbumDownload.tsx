"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { call, messageOf } from "@/lib/api/client";
import type { Archive } from "@/lib/api/types";
import { anyPreparing, archiveAction, progressPercent } from "@/lib/archives";
import { ago, bytes, plural } from "@/lib/format";

const POLL_MS = 3000;

/** The album's archives, read when the sheet opens, then again every few seconds while one is being prepared. */
function useArchives(read: () => Promise<Archive[]>, open: boolean) {
  const [archives, setArchives] = useState<Archive[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const readRef = useRef(read);
  readRef.current = read;

  const load = useCallback(async () => {
    try {
      setArchives(await readRef.current());
      setError(null);
    } catch (e) {
      setError(messageOf(e));
    }
  }, []);

  useEffect(() => {
    if (open) load();
  }, [open, load]);

  const preparing = archives !== null && anyPreparing(archives);
  useEffect(() => {
    if (!open || !preparing) return;
    const id = setInterval(() => document.visibilityState === "visible" && load(), POLL_MS);
    return () => clearInterval(id);
  }, [open, preparing, load]);

  return { archives, setArchives, error, setError };
}

function sizeOf(a: Archive): string | null {
  if (a.state === "ready" && a.size_bytes) return bytes(a.size_bytes);
  return a.estimated_bytes ? t.archive.approx(bytes(a.estimated_bytes)) : null;
}

function stateLine(a: Archive, guest: boolean, live: boolean): string | null {
  switch (archiveAction(a, { guest, live })) {
    case "download":
      return t.archive.readyAt(ago(a.built_at));
    case "wait": {
      const percent = progressPercent(a);
      return percent === null ? t.archive.preparing : t.archive.progress(percent);
    }
    case "update":
      return t.archive.stale;
    case "retry":
      return t.archive.failed;
    case "none":
      return t.archive.guestLive;
    default:
      return null;
  }
}

function ArchiveRow({
  archive,
  href,
  guest,
  live,
  onPrepare,
}: {
  archive: Archive;
  href: string;
  guest: boolean;
  live: boolean;
  onPrepare: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const action = archiveAction(archive, { guest, live });
  const size = sizeOf(archive);
  const line = stateLine(archive, guest, live);
  const percent = action === "wait" ? progressPercent(archive) : null;

  async function prepare() {
    setBusy(true);
    try {
      await onPrepare();
    } finally {
      setBusy(false);
    }
  }

  const label = { prepare: t.archive.prepare, update: t.archive.update, retry: t.archive.retry }[
    action as "prepare" | "update" | "retry"
  ];
  return (
    <li className="archive-row" id={`archive-${archive.kind}`} data-state={archive.state}>
      <span className="archive-icon" aria-hidden="true">
        <Icon name={archive.kind === "raw" ? "aperture" : "image"} />
      </span>
      <div className="archive-txt">
        <strong>{t.archive.kinds[archive.kind]}</strong>
        <span className="small muted" suppressHydrationWarning>
          {plural(archive.count, t.plural.photo)}
          {size && ` · ${size}`}
        </span>
        {line && (
          <span className="small archive-state" aria-live="polite" suppressHydrationWarning>
            {line}
          </span>
        )}
        {action === "wait" && (
          <span className="archive-meter" aria-hidden="true">
            <span style={{ width: `${percent ?? 8}%` }} className={percent === null ? "is-indeterminate" : undefined} />
          </span>
        )}
      </div>
      {action === "download" && (
        <a className="btn btn-accent btn-sm archive-action" href={href} download>
          <Icon name="download" />
          {t.archive.download}
        </a>
      )}
      {label && (
        <button type="button" className="btn btn-ghost btn-sm archive-action" onClick={prepare} disabled={busy}>
          <Icon name={action === "prepare" ? "download" : "refresh"} />
          {label}
        </button>
      )}
    </li>
  );
}

/** The sheet listing the archives. `onClose` however it closes (button, Escape, backdrop): polling stops. */
function DownloadSheet({
  dialog,
  onClose,
  title,
  lede,
  archives,
  error,
  guest,
  live,
  hrefFor,
  onPrepare,
}: {
  dialog: React.RefObject<HTMLDialogElement | null>;
  onClose: () => void;
  title: string;
  lede: string;
  archives: Archive[] | null;
  error: string | null;
  guest: boolean;
  live: boolean;
  hrefFor: (a: Archive) => string;
  onPrepare: (a: Archive) => Promise<void>;
}) {
  const actions = (archives ?? []).map((a) => archiveAction(a, { guest, live }));
  const waiting = actions.some((a) => a === "prepare" || a === "wait" || a === "update" || a === "retry");
  return (
    <dialog ref={dialog} className="modal archive-modal" aria-labelledby="archive-title" onClose={onClose}>
      <div className="body">
        <div className="spread" style={{ flexWrap: "nowrap" }}>
          <h2 id="archive-title">{title}</h2>
          <button type="button" className="btn btn-quiet btn-icon" onClick={() => dialog.current?.close()}>
            <Icon name="close" label={t.archive.close} />
          </button>
        </div>
        <p className="muted">{lede}</p>
        {error && (
          <p className="alert" role="alert">
            <Icon name="alert" />
            {error}
          </p>
        )}
        {archives && archives.length === 0 && <p className="muted">{t.archive.empty}</p>}
        {archives && archives.length > 0 && (
          <ul className="archive-list">
            {archives.map((a) => (
              <ArchiveRow
                key={a.kind}
                archive={a}
                href={hrefFor(a)}
                guest={guest}
                live={live}
                onPrepare={() => onPrepare(a)}
              />
            ))}
          </ul>
        )}
        {live && !guest && <p className="small muted">{t.archive.liveHint}</p>}
        {waiting && <p className="small muted">{guest ? t.archive.guestPrepareHint : t.archive.prepareHint}</p>}
        <p className="small muted">{t.archive.retention}</p>
      </div>
    </dialog>
  );
}

/** "Download" on an album page: one .zip of the JPEGs, one of the RAW files. Not on the camera roll. */
export function AlbumDownload({ albumId, live }: { albumId: string; live: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const base = `/me/albums/${albumId}/archives`;
  const { archives, setArchives, error, setError } = useArchives(
    async () => (await call<{ archives: Archive[] }>("GET", base)).archives,
    open,
  );

  async function prepare(a: Archive) {
    try {
      setArchives((await call<{ archives: Archive[] }>("POST", `${base}/${a.kind}`, {})).archives);
    } catch (e) {
      setError(messageOf(e));
    }
  }

  return (
    <>
      <button
        type="button"
        className="btn btn-ghost btn-sm"
        id="album-download"
        onClick={() => {
          setOpen(true);
          ref.current?.showModal();
        }}
      >
        <Icon name="download" />
        {t.archive.button}
      </button>
      <DownloadSheet
        dialog={ref}
        onClose={() => setOpen(false)}
        title={t.archive.title}
        lede={t.archive.lede}
        archives={archives}
        error={error}
        guest={false}
        live={live}
        hrefFor={(a) => `/api${base}/${a.kind}/download`}
        onPrepare={prepare}
      />
    </>
  );
}

/** "Download all" on the guest page: one .zip, JPEG originals and the web size of RAW-only shots. */
export function GuestDownload({ slug, live }: { slug: string; live: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  const base = `/public/albums/${slug}/archive`;
  const asList = (a: Archive | null) => (a ? [a] : []);
  const { archives, setArchives, error, setError } = useArchives(
    async () => asList((await call<{ archive: Archive | null }>("GET", base)).archive),
    open,
  );

  async function prepare() {
    try {
      setArchives(asList((await call<{ archive: Archive | null }>("POST", base, {})).archive));
    } catch (e) {
      setError(messageOf(e));
    }
  }

  return (
    <>
      <button
        type="button"
        className="btn btn-sm guest-download"
        id="guest-download"
        onClick={() => {
          setOpen(true);
          ref.current?.showModal();
        }}
      >
        <Icon name="download" />
        {t.archive.guestButton}
      </button>
      <DownloadSheet
        dialog={ref}
        onClose={() => setOpen(false)}
        title={t.archive.guestTitle}
        lede={t.archive.guestLede}
        archives={archives}
        error={error}
        guest
        live={live}
        hrefFor={() => `/api${base}/download`}
        onPrepare={prepare}
      />
    </>
  );
}
