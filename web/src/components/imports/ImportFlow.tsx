"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { Icon, type IconName } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { call, messageOf } from "@/lib/api/client";
import type { AlbumList, AlbumSummary, ImportPresetId, ImportSettings, Space } from "@/lib/api/types";
import { ago, bytes, num, plural } from "@/lib/format";

const LIVE_WINDOW_MS = 10 * 60 * 1000;

function limitsLabel(p: { max_px: number | null; max_bytes: number | null }) {
  return p.max_px && p.max_bytes ? t.imports.limits(num(p.max_px), bytes(p.max_bytes)) : t.imports.noLimit;
}

/**
 * Camera → quality → album, drawn as a route: three stops joined by a line a photo travels along
 * while the camera is sending. Quality and album are buttons opening their settings in place.
 * `albums` is only passed on the photographer's own space (the admin view cannot change the album).
 * Lays out as a row in the page, as a column in the dark settings drawer (camera page, phone).
 */
export function ImportFlow({ space, importPath, albums }: { space: Space; importPath: string; albums?: AlbumList }) {
  const { ftp, user } = space;
  const settings = space.import;
  const current = settings.presets.find((p) => p.id === settings.preset);
  const live = space.live_album;

  let camera: { text: string; tone: "live" | "off" | "danger" };
  if (user.disabled || ftp.enabled === false) camera = { text: t.flow.cameraSuspended, tone: "danger" };
  else if (!ftp.last_login) camera = { text: t.flow.cameraWaiting, tone: "off" };
  else {
    const recent = Date.now() - new Date(ftp.last_login).getTime() < LIVE_WINDOW_MS;
    camera = recent
      ? { text: t.flow.cameraLive(ago(ftp.last_login)), tone: "live" }
      : { text: t.flow.cameraSeen(ago(ftp.last_login)), tone: "off" };
  }

  return (
    <section
      className={`card flow${camera.tone === "live" ? " is-live" : ""}`}
      aria-labelledby="flow-title"
      id="import-flow"
    >
      <div className="flow-head">
        <h2 id="flow-title">{t.flow.title}</h2>
        <p className="muted small">{t.flow.subtitle}</p>
      </div>
      <ol className="route">
        <li className={`stop tone-${camera.tone}`}>
          <div className="stop-in">
            <Stop icon="camera" label={t.flow.camera}>
              <strong className="stop-value" suppressHydrationWarning>
                <span className="stop-dot" aria-hidden="true" />
                {camera.text}
              </strong>
              <span className="stop-sub mono">{ftp.username}</span>
            </Stop>
          </div>
        </li>
        <li className="stop">
          <QualityDialog settings={settings} path={importPath}>
            <Stop icon="settings" label={t.flow.quality} editable>
              <strong className="stop-value">
                {settings.preset === "custom" ? t.imports.custom : t.imports.presets[settings.preset]!.label}
              </strong>
              <span className="stop-sub">{limitsLabel(current ?? settings)}</span>
            </Stop>
          </QualityDialog>
        </li>
        <li className={`stop${live ? " is-album-live" : ""}`}>
          {albums ? (
            <AlbumDialog albums={albums}>
              <AlbumStop live={live} />
            </AlbumDialog>
          ) : (
            <div className="stop-in">
              <AlbumStop live={live} readOnly />
            </div>
          )}
        </li>
      </ol>
    </section>
  );
}

function AlbumStop({ live, readOnly = false }: { live: Space["live_album"]; readOnly?: boolean }) {
  return (
    <Stop icon="image" label={t.flow.album} editable={!readOnly}>
      <strong className="stop-value">{live ? live.name : t.albums.roll}</strong>
      <span className="stop-sub">{live ? t.flow.albumLiveHint : t.flow.albumRollHint}</span>
    </Stop>
  );
}

/** A stop's content: its icon node, what it is, its current value; a pencil when it can be changed. */
function Stop({
  icon,
  label,
  editable = false,
  children,
}: {
  icon: IconName;
  label: string;
  editable?: boolean;
  children: React.ReactNode;
}) {
  return (
    <>
      <span className="stop-node" aria-hidden="true">
        <Icon name={icon} />
      </span>
      <span className="stop-body">
        <span className="stop-label">{label}</span>
        {children}
      </span>
      {editable && (
        <span className="stop-edit" aria-hidden="true">
          <Icon name="edit" />
        </span>
      )}
    </>
  );
}

/** Shared <dialog> plumbing: open/close, busy state, localized error. */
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
  return { ref, busy, error, setError, run };
}

function EditDialog({
  title,
  body,
  onOpen,
  onSave,
  d,
  trigger,
  children,
}: {
  title: string;
  body: string;
  onOpen: () => void;
  onSave: () => void;
  d: ReturnType<typeof useDialog>;
  /** The stop opening the dialog. */
  trigger: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <>
      <button
        type="button"
        className="stop-in flow-edit"
        title={`${t.flow.change} · ${title}`}
        onClick={() => {
          onOpen();
          d.ref.current?.showModal();
        }}
      >
        {trigger}
      </button>
      <dialog ref={d.ref} className="modal modal-wide" onClose={() => d.setError(null)}>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            onSave();
          }}
        >
          <div className="body">
            <h2>{title}</h2>
            <p className="muted">{body}</p>
            {children}
            {d.error && (
              <p className="alert" role="alert">
                <Icon name="alert" />
                {d.error}
              </p>
            )}
          </div>
          <div className="actions">
            <button type="button" className="btn btn-ghost" onClick={() => d.ref.current?.close()} disabled={d.busy}>
              {t.common.cancel}
            </button>
            <button type="submit" className="btn" disabled={d.busy}>
              {d.busy && <span className="spinner" />}
              {t.flow.save}
            </button>
          </div>
        </form>
      </dialog>
    </>
  );
}

function QualityDialog({
  settings,
  path,
  children,
}: {
  settings: ImportSettings;
  path: string;
  children: React.ReactNode;
}) {
  const router = useRouter();
  const d = useDialog();
  const [choice, setChoice] = useState<ImportPresetId | "custom">(settings.preset);

  return (
    <EditDialog
      title={t.flow.qualityTitle}
      body={t.flow.qualityBody}
      d={d}
      trigger={children}
      onOpen={() => setChoice(settings.preset)}
      onSave={() =>
        d.run(async () => {
          if (choice !== settings.preset && choice !== "custom") await call("PUT", path, { preset: choice });
          router.refresh();
        })
      }
    >
      <fieldset className="choices" disabled={d.busy}>
        <legend className="sr-only">{t.flow.qualityTitle}</legend>
        {settings.presets.map((p) => (
          <label key={p.id} className="choice">
            <input type="radio" name="preset" checked={choice === p.id} onChange={() => setChoice(p.id)} />
            <span className="choice-body">
              <span className="choice-title">
                <strong>{t.imports.presets[p.id]!.label}</strong>
                <span className="muted small">{limitsLabel(p)}</span>
              </span>
              <span className="muted small">{t.imports.presets[p.id]!.hint}</span>
            </span>
          </label>
        ))}
      </fieldset>
      <p className="note muted small" style={{ alignItems: "flex-start" }}>
        <Icon name="info" />
        <span>{t.imports.note}</span>
      </p>
    </EditDialog>
  );
}

function AlbumDialog({ albums, children }: { albums: AlbumList; children: React.ReactNode }) {
  const router = useRouter();
  const d = useDialog();
  const [choice, setChoice] = useState<string>(albums.live_album_id ?? "roll");
  const [name, setName] = useState("");
  const options: AlbumSummary[] = [albums.roll, ...albums.albums];

  return (
    <EditDialog
      title={t.flow.albumTitle}
      body={t.flow.albumBody}
      d={d}
      trigger={children}
      onOpen={() => {
        setChoice(albums.live_album_id ?? "roll");
        setName("");
      }}
      onSave={() =>
        d.run(async () => {
          if (name.trim()) await call("POST", "/me/albums", { name, live: true });
          else await call("PUT", "/me/live-album", { album_id: choice === "roll" ? null : choice });
          router.refresh();
        })
      }
    >
      <fieldset className="choices choices-scroll" disabled={d.busy || Boolean(name.trim())}>
        <legend className="sr-only">{t.flow.albumTitle}</legend>
        {options.map((a) => (
          <label key={a.id} className="choice">
            <input type="radio" name="album" checked={choice === a.id} onChange={() => setChoice(a.id)} />
            <span className="choice-body">
              <span className="choice-title">
                <strong>{a.id === "roll" ? t.albums.roll : a.name}</strong>
                <span className="muted small">{plural(a.count, t.plural.photo)}</span>
              </span>
              {a.id === "roll" && <span className="muted small">{t.albums.rollHint}</span>}
            </span>
          </label>
        ))}
      </fieldset>
      <div className="field">
        <label htmlFor="flow-new-album">{t.flow.orNew}</label>
        <input
          id="flow-new-album"
          className="input"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder={t.albums.namePlaceholder}
          maxLength={120}
          minLength={2}
        />
      </div>
    </EditDialog>
  );
}
