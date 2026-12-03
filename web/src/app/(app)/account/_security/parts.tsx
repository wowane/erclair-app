"use client";

import type { RefObject } from "react";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";

/** On / off segmented switch (the whole second step, or the e-mailed code). */
export function OnOff({
  id,
  label,
  value,
  onPick,
  disabled,
  offTitle,
}: {
  id: string;
  label: string;
  value: boolean;
  onPick: (next: boolean) => void;
  disabled?: (option: boolean) => boolean;
  offTitle?: string;
}) {
  return (
    <div className="seg" role="radiogroup" aria-label={label} id={id}>
      {[false, true].map((v) => (
        <button
          key={String(v)}
          type="button"
          role="radio"
          aria-checked={v === value}
          aria-pressed={v === value}
          data-value={v ? "on" : "off"}
          disabled={disabled?.(v)}
          title={v ? undefined : offTitle}
          onClick={() => onPick(v)}
        >
          {v ? t.mfa.on : t.mfa.off}
        </button>
      ))}
    </div>
  );
}

/** The six-digit code typed to prove a factor works. */
export function CodeField({
  id,
  value,
  error,
  onChange,
}: {
  id: string;
  value: string;
  error: string | null;
  onChange: (value: string) => void;
}) {
  return (
    <div className="field">
      <label htmlFor={id}>{t.mfa.code}</label>
      <input
        id={id}
        className="input"
        inputMode="numeric"
        autoComplete="one-time-code"
        maxLength={7}
        value={value}
        aria-invalid={!!error}
        onChange={(e) => onChange(e.target.value)}
      />
      {error && <span className="error">{error}</span>}
    </div>
  );
}

/** What the password dialog is about: the action waits for the password, then runs with it. */
export type Ask = {
  title: string;
  body: string;
  confirm: string;
  danger?: boolean;
  run: (password: string) => Promise<void>;
};

/** The dialog every change goes through: the current password, then `ask.run`. */
export function PasswordDialog({
  dialog,
  ask,
  password,
  error,
  formError,
  busy,
  onPassword,
  onSubmit,
  onClose,
}: {
  dialog: RefObject<HTMLDialogElement | null>;
  ask: Ask | null;
  password: string;
  error: string | null;
  formError: string | null;
  busy: boolean;
  onPassword: (value: string) => void;
  onSubmit: () => void;
  onClose: () => void;
}) {
  return (
    <dialog ref={dialog} className="modal" id="mfa-password-dialog" onClose={() => ask && onClose()}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onSubmit();
        }}
      >
        <div className="body">
          <h2>{ask?.title}</h2>
          <p className="muted">{ask?.body}</p>
          <div className="field" style={{ marginTop: 12 }}>
            <label htmlFor="mfa-password">{t.mfa.password}</label>
            <input
              id="mfa-password"
              type="password"
              className="input"
              autoComplete="current-password"
              autoFocus
              value={password}
              aria-invalid={!!error}
              onChange={(e) => onPassword(e.target.value)}
            />
            {error && <span className="error">{error}</span>}
          </div>
          {formError && (
            <p className="alert" role="alert">
              <Icon name="alert" />
              {formError}
            </p>
          )}
        </div>
        <div className="actions">
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            {t.common.cancel}
          </button>
          <button
            type="submit"
            className={`btn ${ask?.danger ? "btn-danger-solid" : ""}`}
            id="mfa-password-confirm"
            disabled={busy || !password}
          >
            {busy && <span className="spinner" />}
            {ask?.confirm}
          </button>
        </div>
      </form>
    </dialog>
  );
}
