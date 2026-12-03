"use client";

import { useEffect, useRef, useState } from "react";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { canSaveToGallery, downloadAll, fetchOriginal, SAVE_BATCH, type SavablePhoto, savable } from "@/lib/save";
import { toast } from "@/lib/toast";

type State =
  | { phase: "idle" }
  | { phase: "preparing"; done: number; total: number }
  // The files are in memory, the share sheet needs a tap of its own (a browser only opens it
  // right after a user gesture, and fetching full-size files takes longer than that gesture lasts).
  | { phase: "ready"; from: number; count: number; total: number }
  | { phase: "error"; message: string };

/** Phones and tablets: "Save to the gallery" for one photo or a selection, full-size originals through the
 *  share sheet (several batches when the selection is large; each one asks for a tap). `iconOnly` fits the viewer's toolbar.
 *  Computers: a plain download of the selection (nothing in the viewer, which has its own download button). */
export function SaveToGallery({
  id,
  photos,
  className,
  iconOnly = false,
  disabled = false,
}: {
  id?: string;
  photos: SavablePhoto[];
  className: string;
  iconOnly?: boolean;
  disabled?: boolean;
}) {
  const [state, setState] = useState<State>({ phase: "idle" });
  // Known after mount only: the server cannot tell a phone from a computer.
  const [phone, setPhone] = useState(false);
  useEffect(() => setPhone(canSaveToGallery()), []);
  useEffect(() => {
    if (state.phase === "error") toast.error(state.message);
  }, [state]);
  const files = useRef<File[]>([]);
  const list = useRef<SavablePhoto[]>([]);

  /** Fetch the batch starting at `from`, then try the share sheet right away (works for a quick fetch). */
  async function prepare(from: number) {
    const total = list.current.length;
    const slice = list.current.slice(from, from + SAVE_BATCH);
    try {
      files.current = [];
      for (const p of slice) {
        setState({ phase: "preparing", done: files.current.length + from, total });
        files.current.push(await fetchOriginal(p));
      }
    } catch {
      return setState({ phase: "error", message: t.save.failed });
    }
    setState({ phase: "ready", from, count: files.current.length, total });
    await share(from);
  }

  async function share(from: number) {
    try {
      await navigator.share({ files: files.current });
    } catch (e) {
      const name = e instanceof DOMException ? e.name : "";
      if (name === "NotAllowedError") return; // stay "ready": the next tap is a fresh gesture
      if (name === "AbortError") return setState({ phase: "idle" }); // closed the sheet
      return setState({ phase: "error", message: t.save.failed });
    }
    const next = from + SAVE_BATCH;
    if (next < list.current.length) return void prepare(next);
    setState({ phase: "idle" });
  }

  async function onClick() {
    if (state.phase === "preparing") return;
    if (state.phase === "ready") return void share(state.from);
    if (!phone) return void (await downloadAll(photos));
    const jpegs = photos.filter(savable);
    if (jpegs.length === 0) return setState({ phase: "error", message: t.save.noJpeg });
    list.current = jpegs;
    setState({ phase: "preparing", done: 0, total: jpegs.length });
    await prepare(0);
  }

  if (!phone && iconOnly) return null;

  const label = !phone
    ? t.save.download(photos.length)
    : state.phase === "preparing"
      ? t.save.preparing(state.done, state.total)
      : state.phase === "ready"
        ? state.from === 0 && state.count === state.total
          ? t.save.ready(state.count)
          : t.save.next(state.from + 1, state.from + state.count, state.total)
        : photos.length > 1
          ? t.save.buttonN(photos.length)
          : t.save.button;

  return (
    <button
      id={id}
      type="button"
      className={className}
      onClick={onClick}
      disabled={disabled || state.phase === "preparing"}
      title={phone ? t.save.button : t.save.download(1)}
      aria-label={iconOnly && state.phase === "idle" ? t.save.button : undefined}
    >
      {state.phase === "preparing" ? (
        <span className="spinner" aria-hidden="true" />
      ) : (
        <Icon name={phone ? "image" : "download"} />
      )}
      {(!iconOnly || state.phase !== "idle") && <span className="save-label">{label}</span>}
    </button>
  );
}
