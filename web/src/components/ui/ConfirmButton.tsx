"use client";

import { useRef, useState } from "react";

import { t } from "@/i18n";
import { toast } from "@/lib/toast";

import { Icon, type IconName } from "./Icon";

/** A button that opens a native <dialog> before running a (possibly async) action. */
export function ConfirmButton({
  children,
  className = "btn btn-ghost",
  id,
  icon,
  label,
  disabled,
  title,
  body,
  confirmLabel,
  danger,
  onConfirm,
}: {
  children?: React.ReactNode;
  className?: string;
  id?: string;
  icon?: IconName;
  /** Accessible name and tooltip, for icon-only buttons. */
  label?: string;
  disabled?: boolean;
  title: string;
  body: React.ReactNode;
  confirmLabel: string;
  danger?: boolean;
  onConfirm: () => Promise<void> | void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);

  async function run() {
    setBusy(true);
    try {
      await onConfirm();
      ref.current?.close();
    } catch (e) {
      // The dialog has done its job: the failure floats above the page instead of piling onto the question.
      ref.current?.close();
      toast.error(e instanceof Error ? e.message : t.errors.generic);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button
        type="button"
        id={id}
        className={className}
        onClick={() => ref.current?.showModal()}
        disabled={disabled}
        title={label}
        aria-label={label}
      >
        {icon && <Icon name={icon} />}
        {children}
      </button>
      <dialog ref={ref} className="modal">
        <div className="body">
          <h2>{title}</h2>
          <div className="muted">{body}</div>
        </div>
        <div className="actions">
          <button type="button" className="btn btn-ghost" onClick={() => ref.current?.close()} disabled={busy}>
            {t.common.cancel}
          </button>
          <button
            type="button"
            className={`btn ${danger ? "btn-danger-solid" : ""}`}
            onClick={run}
            disabled={busy}
            autoFocus
          >
            {busy && <span className="spinner" />}
            {confirmLabel}
          </button>
        </div>
      </dialog>
    </>
  );
}
