"use client";

import { useState } from "react";
import { Feedback, Lock } from "@/components/admin/SettingsParts";
import { Icon } from "@/components/ui/Icon";
import { useAction } from "@/components/ui/useAction";
import { t } from "@/i18n";
import { call, messageOf } from "@/lib/api/client";
import type { InstanceSetting, InstanceSettingKey } from "@/lib/api/types";

const TEXT_FIELDS = ["mail_from", "smtp_host", "smtp_port", "smtp_user", "mail_api_url"] as const;
type SecretKey = "smtp_password" | "mail_api_key";
type Draft = Record<(typeof TEXT_FIELDS)[number] | "mail_provider" | "smtp_security", string>;
/** A secret is kept, replaced by a new value, or removed. */
type SecretDraft = { mode: "keep" | "replace" | "remove"; value: string };

const byKey = (list: InstanceSetting[]) =>
  Object.fromEntries(list.map((s) => [s.key, s])) as Record<InstanceSettingKey, InstanceSetting>;

function draftOf(map: Record<InstanceSettingKey, InstanceSetting>): Draft {
  return {
    mail_provider: map.mail_provider.value ?? "none",
    smtp_security: map.smtp_security.value ?? "starttls",
    mail_from: map.mail_from.value ?? "",
    smtp_host: map.smtp_host.value ?? "",
    smtp_port: map.smtp_port.value ?? "587",
    smtp_user: map.smtp_user.value ?? "",
    mail_api_url: map.mail_api_url.value ?? "",
  };
}

/** How e-mail leaves the instance: none, your own SMTP server or an HTTP API. Secrets are write-only: the API only
 *  says whether one is saved, so the field is empty and offers to replace or remove it. */
export function MailSettings({ settings, adminEmail }: { settings: InstanceSetting[]; adminEmail: string | null }) {
  const m = t.settings.mail;
  const [map, setMap] = useState(() => byKey(settings));
  const [draft, setDraft] = useState<Draft>(() => draftOf(byKey(settings)));
  const [secrets, setSecrets] = useState<Record<SecretKey, SecretDraft>>({
    smtp_password: { mode: "keep", value: "" },
    mail_api_key: { mode: "keep", value: "" },
  });
  const [dirty, setDirty] = useState(false);
  const { busy, done: saved, run, reset, fieldError, formError } = useAction();

  const provider = draft.mail_provider;
  const locked = (k: InstanceSettingKey) => map[k].locked;
  const change = (patch: Partial<Draft>) => {
    setDraft((d) => ({ ...d, ...patch }));
    setDirty(true);
    reset();
  };
  const changeSecret = (k: SecretKey, next: SecretDraft) => {
    setSecrets((s) => ({ ...s, [k]: next }));
    setDirty(true);
    reset();
  };

  async function save(e: React.FormEvent) {
    e.preventDefault();
    const body: Record<string, string | null> = {};
    const send = (k: InstanceSettingKey, v: string | null) => {
      if (!locked(k)) body[k] = v;
    };
    send("mail_provider", draft.mail_provider);
    send("smtp_security", draft.smtp_security);
    // Blank text fields go back to their default, which is empty (port: 587).
    for (const k of TEXT_FIELDS) send(k, draft[k].trim() || null);
    for (const k of ["smtp_password", "mail_api_key"] as const) {
      const s = secrets[k];
      if (s.mode === "remove") send(k, null);
      else if (s.mode === "replace" && s.value.trim()) send(k, s.value);
    }
    await run(async () => {
      const { settings: next } = await call<{ settings: InstanceSetting[] }>("PUT", "/admin/settings", body);
      const nextMap = byKey(next);
      setMap(nextMap);
      setDraft(draftOf(nextMap));
      setSecrets({ smtp_password: { mode: "keep", value: "" }, mail_api_key: { mode: "keep", value: "" } });
      setDirty(false);
    });
  }

  const everythingLocked = (["mail_provider", "mail_from"] as const).every(locked);

  return (
    <form className="mail-form" onSubmit={save} noValidate id="mail-settings">
      <div className="field mail-mode">
        <span className="setting-label" id="mail-provider-label">
          {m.provider} <Lock setting={map.mail_provider} />
        </span>
        <div className="seg seg-fill" role="radiogroup" aria-labelledby="mail-provider-label" id="mail-provider">
          {(["smtp", "api", "none"] as const).map((p) => (
            <button
              key={p}
              type="button"
              role="radio"
              aria-checked={provider === p}
              aria-pressed={provider === p}
              data-value={p}
              disabled={locked("mail_provider")}
              onClick={() => change({ mail_provider: p })}
            >
              {m.providers[p].label}
            </button>
          ))}
        </div>
        <span className="hint">{m.providers[provider as "smtp" | "api" | "none"]?.hint}</span>
      </div>

      {provider !== "none" && (
        <div className="fgrid">
          <div className="field c-6">
            <label htmlFor="mail-from">
              {m.from} <Lock setting={map.mail_from} />
            </label>
            <input
              id="mail-from"
              className="input"
              value={draft.mail_from}
              disabled={locked("mail_from")}
              onChange={(e) => change({ mail_from: e.target.value })}
              placeholder="Photos <noreply@example.com>"
              autoCapitalize="none"
              spellCheck={false}
              aria-invalid={!!fieldError("mail_from")}
            />
            {fieldError("mail_from") && <span className="error">{fieldError("mail_from")}</span>}
          </div>

          {provider === "smtp" && (
            <>
              <div className="field c-3">
                <label htmlFor="smtp-host">
                  {m.smtp.host} <Lock setting={map.smtp_host} />
                </label>
                <input
                  id="smtp-host"
                  className="input mono"
                  value={draft.smtp_host}
                  disabled={locked("smtp_host")}
                  onChange={(e) => change({ smtp_host: e.target.value })}
                  placeholder="smtp.example.com"
                  autoCapitalize="none"
                  spellCheck={false}
                  aria-invalid={!!fieldError("smtp_host")}
                />
                {fieldError("smtp_host") && <span className="error">{fieldError("smtp_host")}</span>}
              </div>
              <div className="field c-1">
                <label htmlFor="smtp-port">
                  {m.smtp.port} <Lock setting={map.smtp_port} />
                </label>
                <input
                  id="smtp-port"
                  className="input mono"
                  inputMode="numeric"
                  value={draft.smtp_port}
                  disabled={locked("smtp_port")}
                  onChange={(e) => change({ smtp_port: e.target.value })}
                  aria-invalid={!!fieldError("smtp_port")}
                />
                {fieldError("smtp_port") && <span className="error">{fieldError("smtp_port")}</span>}
              </div>
              <div className="field c-2">
                <label htmlFor="smtp-security">
                  {m.smtp.security} <Lock setting={map.smtp_security} />
                </label>
                <select
                  id="smtp-security"
                  className="input"
                  value={draft.smtp_security}
                  disabled={locked("smtp_security")}
                  onChange={(e) => change({ smtp_security: e.target.value })}
                >
                  {(["starttls", "tls", "none"] as const).map((v) => (
                    <option key={v} value={v}>
                      {m.securities[v]}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field c-3">
                <label htmlFor="smtp-user">
                  {m.smtp.user} <Lock setting={map.smtp_user} />
                </label>
                <input
                  id="smtp-user"
                  className="input"
                  value={draft.smtp_user}
                  disabled={locked("smtp_user")}
                  onChange={(e) => change({ smtp_user: e.target.value })}
                  autoComplete="off"
                  autoCapitalize="none"
                  spellCheck={false}
                />
              </div>
              <SecretField
                id="smtp-password"
                label={m.smtp.password}
                setting={map.smtp_password}
                draft={secrets.smtp_password}
                onChange={(d) => changeSecret("smtp_password", d)}
                className="c-3"
              />
              <p className="muted small c-6">{m.securityHint}</p>
            </>
          )}

          {provider === "api" && (
            <>
              <div className="field c-3">
                <label htmlFor="mail-api-url">
                  {m.apiUrl} <Lock setting={map.mail_api_url} />
                </label>
                <input
                  id="mail-api-url"
                  className="input mono"
                  type="url"
                  value={draft.mail_api_url}
                  disabled={locked("mail_api_url")}
                  onChange={(e) => change({ mail_api_url: e.target.value })}
                  autoCapitalize="none"
                  spellCheck={false}
                  aria-invalid={!!fieldError("mail_api_url")}
                />
                {fieldError("mail_api_url") && <span className="error">{fieldError("mail_api_url")}</span>}
              </div>
              <SecretField
                id="mail-api-key"
                label={m.apiKey}
                setting={map.mail_api_key}
                draft={secrets.mail_api_key}
                onChange={(d) => changeSecret("mail_api_key", d)}
                className="c-3"
              />
              <p className="muted small c-6">{m.apiUrlHint}</p>
            </>
          )}
        </div>
      )}

      {formError && (
        <p className="alert" role="alert">
          <Icon name="alert" />
          {formError}
        </p>
      )}
      <Feedback error={null} saved={saved} />
      {!everythingLocked && (
        <div className="row" style={{ justifyContent: "flex-end" }}>
          <button type="submit" className="btn" disabled={busy || !dirty}>
            {busy && <span className="spinner" />}
            {m.save}
          </button>
        </div>
      )}

      {provider !== "none" && <TestMessage disabled={dirty} adminEmail={adminEmail} />}
    </form>
  );
}

function SecretField({
  id,
  label,
  setting,
  draft,
  onChange,
  className = "",
}: {
  className?: string;
  id: string;
  label: string;
  setting: InstanceSetting;
  draft: SecretDraft;
  onChange: (d: SecretDraft) => void;
}) {
  const m = t.settings.mail;
  const isSet = !!setting.set;
  return (
    <div className={`field ${className}`}>
      <label htmlFor={id}>
        {label} <Lock setting={setting} />
      </label>
      {draft.mode === "replace" || (!isSet && draft.mode !== "remove") ? (
        <div className="row">
          <input
            id={id}
            className="input mono"
            type="password"
            autoComplete="new-password"
            value={draft.value}
            disabled={setting.locked}
            onChange={(e) => onChange({ mode: "replace", value: e.target.value })}
            style={{ flex: 1 }}
          />
          {isSet && (
            <button type="button" className="btn btn-ghost" onClick={() => onChange({ mode: "keep", value: "" })}>
              {m.keep}
            </button>
          )}
        </div>
      ) : (
        <div className="row">
          <span className="secret-state" id={id}>
            <Icon name={isSet && draft.mode === "keep" ? "check" : "close"} />
            {isSet && draft.mode === "keep" ? m.secretSet : m.secretUnset}
          </span>
          {!setting.locked && (
            <>
              <button type="button" className="btn btn-ghost" onClick={() => onChange({ mode: "replace", value: "" })}>
                {m.replace}
              </button>
              {isSet && draft.mode === "keep" && (
                <button type="button" className="btn btn-quiet" onClick={() => onChange({ mode: "remove", value: "" })}>
                  {m.remove}
                </button>
              )}
            </>
          )}
        </div>
      )}
    </div>
  );
}

function TestMessage({ disabled, adminEmail }: { disabled: boolean; adminEmail: string | null }) {
  const m = t.settings.mail.test;
  const [to, setTo] = useState(adminEmail ?? "");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);

  async function send() {
    setBusy(true);
    setResult(null);
    try {
      const r = await call<{ to: string }>("POST", "/admin/mail/test", { to: to.trim() || null });
      setResult({ ok: true, text: m.ok(r.to) });
    } catch (err) {
      setResult({ ok: false, text: messageOf(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="field mail-test" role="group" aria-labelledby="mail-test-title">
      <span className="setting-label" id="mail-test-title">
        {m.title}
      </span>
      <div className="row">
        <input
          className="input"
          type="email"
          value={to}
          onChange={(e) => setTo(e.target.value)}
          aria-label={m.to}
          id="mail-test-to"
          style={{ flex: 1 }}
        />
        <button
          type="button"
          className="btn btn-ghost"
          id="mail-test-send"
          onClick={send}
          disabled={disabled || busy || !to.trim()}
        >
          {busy && <span className="spinner" />}
          {m.button}
        </button>
      </div>
      {disabled && <span className="hint">{m.needsSave}</span>}
      {result && (
        <p className={`alert ${result.ok ? "alert-ok" : ""}`} role={result.ok ? "status" : "alert"}>
          <Icon name={result.ok ? "check" : "alert"} />
          {result.text}
        </p>
      )}
    </div>
  );
}
