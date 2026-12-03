"use client";

import { t } from "@/i18n";
import type { MfaStatus } from "@/lib/api/types";
import { CodeField, OnOff } from "./parts";

/** Codes by e-mail: a switch, then the code that was sent to turn it on. */
export function EmailMethod({
  email,
  on,
  sent,
  blocked,
  code,
  codeError,
  busy,
  onPick,
  onCode,
  onResend,
  onConfirm,
}: {
  email: MfaStatus["email"];
  /** The switch: on while enabled, or while the code that will enable it is awaited. */
  on: boolean;
  sent: boolean;
  /** Why it cannot be turned on (no address, no mail server), or null. */
  blocked: string | null;
  code: string;
  codeError: string | null;
  busy: boolean;
  onPick: (next: boolean) => void;
  onCode: (value: string) => void;
  onResend: () => void;
  onConfirm: () => void;
}) {
  const m = t.mfa.email;
  return (
    <div className="mfa-method" id="mfa-email">
      <div className="action-row">
        <div className="txt">
          <strong>{m.title}</strong>
          <span className="muted small">{email.enabled && email.address ? m.enabledFor(email.address) : m.hint}</span>
          {blocked && <span className="muted small">{blocked}</span>}
        </div>
        {!blocked && <OnOff id="mfa-email-switch" label={m.title} value={on} onPick={onPick} disabled={() => busy} />}
      </div>
      {sent && !email.enabled && (
        <div className="stack mfa-setup">
          <p className="muted">
            {m.sent(email.address ?? "")}{" "}
            <button type="button" className="link-btn" onClick={onResend} disabled={busy}>
              {m.resend}
            </button>
          </p>
          <CodeField id="mfa-email-code" value={code} error={codeError} onChange={onCode} />
          <div className="row" style={{ justifyContent: "flex-end" }}>
            <button type="button" className="btn" id="mfa-email-confirm" onClick={onConfirm} disabled={busy || !code}>
              {busy && <span className="spinner" />}
              {m.confirm}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
