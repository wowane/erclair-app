"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ConfirmButton } from "@/components/ui/ConfirmButton";
import { Icon } from "@/components/ui/Icon";
import { QrCode } from "@/components/ui/QrCode";
import { t } from "@/i18n";
import { call, copyText, messageOf } from "@/lib/api/client";
import type { AlbumSummary, AlbumShare as Share } from "@/lib/api/types";
import { downloadQrPng } from "@/lib/qr";
import { displayUrl, sharePath, shareUrl, slugInput } from "@/lib/share";

const message = (e: unknown) => messageOf(e);

function InlineError({ error }: { error: string | null }) {
  if (!error) return null;
  return (
    <p className="alert" role="alert">
      <Icon name="alert" />
      {error}
    </p>
  );
}

/** "Share" button of an album page: public link, QR code, custom address and optional password. */
export function AlbumShare({ album }: { album: AlbumSummary }) {
  const router = useRouter();
  const ref = useRef<HTMLDialogElement>(null);
  const [share, setShare] = useState<Share | null>(album.share ?? null);
  const [origin, setOrigin] = useState("");
  useEffect(() => setOrigin(window.location.origin), []);
  useEffect(() => setShare(album.share ?? null), [album.share]);

  async function save(body: { slug?: string; password?: string | null }) {
    const next = await call<Share>("PUT", `/me/albums/${album.id}/share`, body);
    setShare(next);
    router.refresh();
  }

  async function stop() {
    await call("DELETE", `/me/albums/${album.id}/share`);
    setShare(null);
    ref.current?.close();
    router.refresh();
  }

  return (
    <>
      <button
        type="button"
        className={share ? "btn btn-accent btn-sm" : "btn btn-sm"}
        onClick={() => ref.current?.showModal()}
        id="share-album"
      >
        <Icon name={share ? "link" : "share"} />
        {share ? t.share.shared : t.share.button}
      </button>
      <dialog ref={ref} className="modal modal-wide share-modal" aria-labelledby="share-title">
        <div className="body">
          <div className="spread" style={{ flexWrap: "nowrap" }}>
            <h2 id="share-title">{t.share.title}</h2>
            <button type="button" className="btn btn-quiet btn-icon" onClick={() => ref.current?.close()}>
              <Icon name="close" label={t.share.close} />
            </button>
          </div>
          {share ? (
            <SharePanel share={share} origin={origin} albumName={album.name ?? ""} onSave={save} onStop={stop} />
          ) : (
            <EnableForm onEnable={save} />
          )}
        </div>
      </dialog>
    </>
  );
}

function EnableForm({ onEnable }: { onEnable: (body: { password?: string }) => Promise<void> }) {
  const [protect, setProtect] = useState(false);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onEnable(protect ? { password } : {});
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="stack" onSubmit={submit} id="share-enable">
      <div className="share-intro">
        <span className="share-intro-icon" aria-hidden="true">
          <Icon name="qr" />
        </span>
        <p className="muted">{t.share.intro}</p>
      </div>
      <label className="check">
        <input type="checkbox" checked={protect} onChange={(e) => setProtect(e.target.checked)} />
        <span>
          {t.share.protect}
          <span className="hint">{t.share.protectHint}</span>
        </span>
      </label>
      {protect && (
        <div className="field">
          <label htmlFor="share-password">{t.share.password}</label>
          <input
            id="share-password"
            className="input"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder={t.share.passwordPlaceholder}
            autoComplete="off"
            minLength={4}
            maxLength={100}
            required
            autoFocus
          />
        </div>
      )}
      <InlineError error={error} />
      <button type="submit" className="btn btn-block" disabled={busy}>
        {busy ? <span className="spinner" /> : <Icon name="link" />}
        {t.share.create}
      </button>
    </form>
  );
}

function SharePanel({
  share,
  origin,
  albumName,
  onSave,
  onStop,
}: {
  share: Share;
  origin: string;
  albumName: string;
  onSave: (body: { slug?: string; password?: string | null }) => Promise<void>;
  onStop: () => Promise<void>;
}) {
  const url = shareUrl(origin, share.slug);
  const [copied, setCopied] = useState(false);

  async function copy() {
    await copyText(url);
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  }

  return (
    <div className="stack" id="share-panel">
      <div className="share-card">
        <div className="share-qr">{origin && <QrCode value={url} label={t.share.qrAlt(displayUrl(url))} />}</div>
        <span className="small share-scan">{t.share.scan}</span>
        <div className="share-linkrow">
          <p className="share-url" id="share-url" suppressHydrationWarning>
            {displayUrl(origin)}
            {sharePath("")}
            <strong>{share.slug}</strong>
          </p>
          <button type="button" className="btn btn-accent btn-sm share-copy" onClick={copy}>
            <Icon name={copied ? "check" : "copy"} />
            {copied ? t.share.linkCopied : t.share.copyLink}
          </button>
        </div>
        <div className="share-actions">
          <a className="btn btn-ghost btn-sm" href={sharePath(share.slug)} target="_blank" rel="noopener">
            <Icon name="external" />
            {t.share.open}
          </a>
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            onClick={() => downloadQrPng(url, `qr-${share.slug}.png`)}
            title={albumName}
          >
            <Icon name="download" />
            {t.share.downloadQr}
          </button>
        </div>
      </div>

      <SlugForm key={share.slug} slug={share.slug} origin={origin} onSave={(slug) => onSave({ slug })} />
      <PasswordSetting share={share} onSave={(password) => onSave({ password })} />

      <div className="share-foot">
        <ConfirmButton
          className="btn btn-danger btn-sm"
          icon="close"
          title={t.share.stopTitle}
          body={t.share.stopBody}
          confirmLabel={t.share.stop}
          danger
          onConfirm={onStop}
        >
          {t.share.stop}
        </ConfirmButton>
      </div>
    </div>
  );
}

function SlugForm({ slug, origin, onSave }: { slug: string; origin: string; onSave: (slug: string) => Promise<void> }) {
  const [value, setValue] = useState(slug);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const clean = value.replace(/-+$/, "");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onSave(clean);
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="share-section" onSubmit={submit}>
      <label htmlFor="share-slug" className="share-label">
        {t.share.address}
      </label>
      <div className="share-slug">
        <span className="share-prefix" suppressHydrationWarning>
          {displayUrl(origin)}/a/
        </span>
        <input
          id="share-slug"
          className="input"
          value={value}
          onChange={(e) => setValue(slugInput(e.target.value))}
          minLength={3}
          maxLength={60}
          spellCheck={false}
          autoCapitalize="none"
          autoComplete="off"
          aria-invalid={Boolean(error)}
          required
        />
        <button type="submit" className="btn btn-sm" disabled={busy || clean === slug || clean.length < 3}>
          {busy && <span className="spinner" />}
          {t.share.save}
        </button>
      </div>
      <p className="small muted">{t.share.addressHint}</p>
      <InlineError error={error} />
    </form>
  );
}

function PasswordSetting({ share, onSave }: { share: Share; onSave: (password: string | null) => Promise<void> }) {
  const [editing, setEditing] = useState(false);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await onSave(password);
      setEditing(false);
      setPassword("");
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="share-section">
      <span className="share-label">{t.share.access}</span>
      <div className="share-access">
        <span className={`share-lock${share.protected ? " on" : ""}`} aria-hidden="true">
          <Icon name={share.protected ? "lock" : "users"} />
        </span>
        <p id="share-access">{share.protected ? t.share.protectedBy : t.share.public}</p>
        {!editing && (
          <div className="row" style={{ gap: 8 }}>
            <button type="button" className="btn btn-ghost btn-sm" onClick={() => setEditing(true)}>
              {share.protected ? t.share.changePassword : t.share.setPassword}
            </button>
            {share.protected && (
              <ConfirmButton
                className="btn btn-quiet btn-sm"
                title={t.share.removeTitle}
                body={t.share.removeBody}
                confirmLabel={t.share.removePassword}
                onConfirm={() => onSave(null)}
              >
                {t.share.removePassword}
              </ConfirmButton>
            )}
          </div>
        )}
      </div>
      {editing && (
        <form className="stack" style={{ gap: 8 }} onSubmit={submit}>
          <div className="share-slug">
            <input
              id="share-new-password"
              className="input"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={t.share.passwordPlaceholder}
              aria-label={t.share.password}
              autoComplete="off"
              minLength={4}
              maxLength={100}
              required
              autoFocus
            />
            <button type="submit" className="btn btn-sm" disabled={busy}>
              {busy && <span className="spinner" />}
              {t.share.save}
            </button>
            <button type="button" className="btn btn-quiet btn-sm" onClick={() => setEditing(false)} disabled={busy}>
              {t.common.cancel}
            </button>
          </div>
          {share.protected && <p className="small muted">{t.share.changeHint}</p>}
          <InlineError error={error} />
        </form>
      )}
    </div>
  );
}
