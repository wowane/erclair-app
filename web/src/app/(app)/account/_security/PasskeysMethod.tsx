"use client";

import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import type { MfaStatus } from "@/lib/api/types";
import { date } from "@/lib/format";

/** Passkeys and security keys: the registered ones (each removable) and a named one to add. */
export function PasskeysMethod({
  passkeys,
  blocked,
  name,
  busy,
  onName,
  onAdd,
  onRemove,
}: {
  passkeys: MfaStatus["passkeys"];
  /** Why no key can be added here (browser, HTTPS), or null. */
  blocked: string | null;
  name: string;
  busy: boolean;
  onName: (value: string) => void;
  onAdd: () => void;
  onRemove: (passkey: MfaStatus["passkeys"][number]) => void;
}) {
  const m = t.mfa.passkeys;
  return (
    <div className="mfa-method" id="mfa-passkeys">
      <div className="action-row">
        <div className="txt">
          <strong>{m.title}</strong>
          <span className="muted small">{m.hint}</span>
        </div>
      </div>
      <h3 className="mfa-sub">
        {m.listTitle}
        <span className="mfa-count">{passkeys.length}</span>
      </h3>
      {passkeys.length === 0 ? (
        <p className="muted small mfa-empty">{m.empty}</p>
      ) : (
        <ul className="mfa-keys">
          {passkeys.map((p) => (
            <li key={p.id} className="mfa-key">
              <span className="mfa-key-icon" aria-hidden="true">
                <Icon name="key" />
              </span>
              <div className="txt">
                <strong>{p.name}</strong>
                <span className="muted small">
                  {m.added(date(p.created_at))} · {p.last_used_at ? m.lastUsed(date(p.last_used_at)) : m.neverUsed}
                </span>
              </div>
              <button
                type="button"
                className="btn btn-ghost"
                title={m.remove}
                aria-label={m.remove}
                onClick={() => onRemove(p)}
              >
                <Icon name="trash" />
              </button>
            </li>
          ))}
        </ul>
      )}
      {blocked ? (
        <p className="muted small">{blocked}</p>
      ) : (
        <div className="row mfa-add">
          <span className="mfa-add-title">{m.addTitle}</span>
          <input
            id="mfa-passkey-name"
            className="input"
            aria-label={m.name}
            placeholder={m.namePlaceholder}
            maxLength={80}
            value={name}
            onChange={(e) => onName(e.target.value)}
          />
          <button type="button" className="btn" id="mfa-passkey-add" onClick={onAdd} disabled={busy}>
            <Icon name="key" />
            {m.add}
          </button>
        </div>
      )}
    </div>
  );
}
