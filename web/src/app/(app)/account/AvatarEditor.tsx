"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { Avatar } from "@/components/ui/Avatar";
import { ConfirmButton } from "@/components/ui/ConfirmButton";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { call, messageOf } from "@/lib/api/client";
import type { User } from "@/lib/api/types";
import { baseScale, type Crop, clampCrop, renderAvatar, ZOOM_MAX } from "@/lib/avatar";

/** Profile photo: tap the avatar (or the button) to pick a picture from the library or the camera,
 *  frame it in a round viewport with one finger (drag) and two (pinch), save. The browser crops and
 *  resizes to a small JPEG, so the API never handles a camera-size picture. */
export function AvatarEditor({ user }: { user: User }) {
  const router = useRouter();
  const input = useRef<HTMLInputElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  const [src, setSrc] = useState<string | null>(null);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  // The object URL lives as long as the dialog needs it.
  useEffect(() => () => void (src && URL.revokeObjectURL(src)), [src]);

  function pick(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = ""; // picking the same picture again must fire change again
    if (!file) return;
    setMessage(null);
    setSrc(URL.createObjectURL(file));
    dialog.current?.showModal();
  }

  async function remove() {
    await call("DELETE", "/me/avatar");
    setMessage({ ok: true, text: t.account.photoRemoved });
    router.refresh();
  }

  return (
    <div className="avatar-editor">
      <button
        type="button"
        id="avatar-pick"
        className="avatar-pick"
        onClick={() => input.current?.click()}
        aria-label={user.avatar_url ? t.account.photoChange : t.account.photoAdd}
      >
        <Avatar user={user} large className="avatar-xl" />
        <span className="avatar-badge" aria-hidden="true">
          <Icon name="camera" />
        </span>
      </button>
      <div className="avatar-side">
        <div>
          <h3>{t.account.photoTitle}</h3>
          <p className="muted small">{t.account.photoHint}</p>
        </div>
        <div className="row">
          <button type="button" className="btn btn-ghost" onClick={() => input.current?.click()}>
            <Icon name="image" />
            {user.avatar_url ? t.account.photoChange : t.account.photoAdd}
          </button>
          {user.avatar_url && (
            <ConfirmButton
              id="avatar-remove"
              className="btn btn-quiet"
              icon="trash"
              title={t.account.photoRemoveTitle}
              body={t.account.photoRemoveBody}
              confirmLabel={t.account.photoRemove}
              danger
              onConfirm={remove}
            >
              {t.account.photoRemove}
            </ConfirmButton>
          )}
        </div>
        {message && (
          <p className={`alert ${message.ok ? "alert-ok" : ""}`} role="status">
            <Icon name={message.ok ? "check" : "alert"} />
            {message.text}
          </p>
        )}
      </div>
      {/* No `capture`: on iPhone the system sheet offers Photo Library, Take Photo and Files. */}
      <input ref={input} id="avatar-file" type="file" accept="image/*" hidden onChange={pick} />
      <dialog
        ref={dialog}
        className="modal avatar-modal"
        onClose={() => {
          setSrc(null);
          router.refresh();
        }}
      >
        {src && (
          <Cropper
            src={src}
            onDone={() => dialog.current?.close()}
            onSaved={() => setMessage({ ok: true, text: t.account.photoUpdated })}
          />
        )}
      </dialog>
    </div>
  );
}

function Cropper({ src, onDone, onSaved }: { src: string; onDone: () => void; onSaved: () => void }) {
  const stage = useRef<HTMLDivElement>(null);
  const img = useRef<HTMLImageElement>(null);
  const pointers = useRef(new Map<number, { x: number; y: number }>());
  const pinch = useRef<{ dist: number; zoom: number } | null>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [view, setView] = useState(280);
  const [crop, setCrop] = useState<Crop>({ zoom: 1, x: 0, y: 0 });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const ready = size.w > 0;

  useEffect(() => {
    const el = stage.current;
    if (!el) return;
    const measure = () => setView(el.clientWidth);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const apply = (next: Crop) => setCrop(clampCrop(next, size.w, size.h, view));
  // The viewport can change (rotation): keep the image covering it.
  useEffect(() => {
    if (ready) setCrop((c) => clampCrop(c, size.w, size.h, view));
  }, [ready, size, view]);

  const distance = () => {
    const [a, b] = [...pointers.current.values()];
    return Math.hypot(a!.x - b!.x, a!.y - b!.y);
  };

  function down(e: React.PointerEvent) {
    e.currentTarget.setPointerCapture(e.pointerId);
    pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    pinch.current = pointers.current.size === 2 ? { dist: distance(), zoom: crop.zoom } : null;
  }

  function move(e: React.PointerEvent) {
    const last = pointers.current.get(e.pointerId);
    if (!last || !ready) return;
    pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pointers.current.size === 2 && pinch.current) {
      apply({ ...crop, zoom: (pinch.current.zoom * distance()) / pinch.current.dist });
    } else if (pointers.current.size === 1) {
      apply({ ...crop, x: crop.x + e.clientX - last.x, y: crop.y + e.clientY - last.y });
    }
  }

  function up(e: React.PointerEvent) {
    pointers.current.delete(e.pointerId);
    pinch.current = null;
    // Lifting one finger of a pinch: the other one keeps dragging from where it is.
  }

  async function save() {
    if (!img.current) return;
    setBusy(true);
    setError(null);
    try {
      await call("PUT", "/me/avatar", { image: renderAvatar(img.current, crop, view) });
      onSaved();
      onDone();
    } catch (e) {
      setError(messageOf(e, t.account.photoUnreadable));
      setBusy(false);
    }
  }

  const scale = ready ? baseScale(size.w, size.h, view) * crop.zoom : 1;
  return (
    <>
      <div className="body">
        <h2>{t.account.photoCropTitle}</h2>
        <p className="muted small">{t.account.photoCropHint}</p>
        <div
          ref={stage}
          id="avatar-stage"
          className="crop-stage"
          onPointerDown={down}
          onPointerMove={move}
          onPointerUp={up}
          onPointerCancel={up}
          onWheel={(e) => apply({ ...crop, zoom: crop.zoom * (e.deltaY < 0 ? 1.08 : 1 / 1.08) })}
        >
          <img
            ref={img}
            src={src}
            alt=""
            draggable={false}
            className="crop-img"
            style={
              ready
                ? {
                    width: size.w * scale,
                    height: size.h * scale,
                    transform: `translate(${view / 2 + crop.x - (size.w * scale) / 2}px, ${view / 2 + crop.y - (size.h * scale) / 2}px)`,
                  }
                : { visibility: "hidden" }
            }
            onLoad={(e) => setSize({ w: e.currentTarget.naturalWidth, h: e.currentTarget.naturalHeight })}
            onError={() => setError(t.account.photoUnreadable)}
          />
          <span className="crop-ring" aria-hidden="true" />
        </div>
        <label className="crop-zoom">
          <span className="sr-only">{t.account.photoZoom}</span>
          <input
            type="range"
            min={1}
            max={ZOOM_MAX}
            step={0.01}
            value={crop.zoom}
            disabled={!ready}
            onChange={(e) => apply({ ...crop, zoom: Number(e.target.value) })}
          />
        </label>
        {error && (
          <p className="alert" role="alert">
            <Icon name="alert" />
            {error}
          </p>
        )}
      </div>
      <div className="actions">
        <button type="button" className="btn btn-ghost" onClick={onDone} disabled={busy}>
          {t.account.photoCancel}
        </button>
        <button type="button" id="avatar-save" className="btn" onClick={save} disabled={!ready || busy}>
          {busy && <span className="spinner" />}
          {t.account.photoSave}
        </button>
      </div>
    </>
  );
}
