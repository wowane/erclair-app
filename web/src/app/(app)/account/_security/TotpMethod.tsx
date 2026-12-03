"use client";

import { CopyField } from "@/components/ui/CopyField";
import { Icon } from "@/components/ui/Icon";
import { QrCode } from "@/components/ui/QrCode";
import { t } from "@/i18n";
import { CodeField } from "./parts";

/** Authenticator app: set up (QR code, secret, first code) or remove. */
export function TotpMethod({
  enabled,
  setup,
  code,
  codeError,
  busy,
  onCode,
  onStart,
  onConfirm,
  onCancel,
  onRemove,
}: {
  enabled: boolean;
  setup: { secret: string; uri: string } | null;
  code: string;
  codeError: string | null;
  busy: boolean;
  onCode: (value: string) => void;
  onStart: () => void;
  onConfirm: () => void;
  onCancel: () => void;
  onRemove: () => void;
}) {
  const m = t.mfa;
  return (
    <div className="mfa-method" id="mfa-totp">
      <div className="action-row">
        <div className="txt">
          <strong>{m.totp.title}</strong>
          <span className="muted small">{m.totp.hint}</span>
        </div>
        {enabled ? (
          <button type="button" className="btn btn-ghost" id="mfa-totp-remove" onClick={onRemove}>
            <Icon name="trash" />
            {m.totp.remove}
          </button>
        ) : (
          !setup && (
            <button type="button" className="btn" id="mfa-totp-start" onClick={onStart} disabled={busy}>
              <Icon name="qr" />
              {m.totp.setup}
            </button>
          )
        )}
      </div>
      {setup && (
        <div className="stack mfa-setup">
          <p className="muted">{m.totp.scan}</p>
          <div className="share-qr">
            <QrCode value={setup.uri} label={m.totp.qr} />
          </div>
          <CopyField k={m.totp.secret} value={setup.secret} />
          <CodeField id="mfa-totp-code" value={code} error={codeError} onChange={onCode} />
          <div className="row" style={{ justifyContent: "flex-end", gap: 8 }}>
            <button type="button" className="btn btn-ghost" onClick={onCancel}>
              {m.cancel}
            </button>
            <button type="button" className="btn" id="mfa-totp-confirm" onClick={onConfirm} disabled={busy || !code}>
              {busy && <span className="spinner" />}
              {m.totp.confirm}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
