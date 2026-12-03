"use client";

import { useEffect, useRef, useState } from "react";

import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { ApiError, call, messageOf } from "@/lib/api/client";
import type { LoginStep, MfaMethod } from "@/lib/api/types";
import { getPasskey, PasskeyCancelled } from "@/lib/webauthn";

const METHOD_ICON = { passkey: "key", totp: "qr", email: "mail", recovery: "lock" } as const;

/** The second step of signing in: one answer, by the method the person picks among those their account has. */
export function MfaStep({ step, onBack }: { step: LoginStep; onBack: (message?: string) => void }) {
  const m = t.mfa.login;
  const usual = step.methods.filter((x) => x !== "recovery");
  const hasRecovery = step.methods.includes("recovery");
  const [method, setMethod] = useState<MfaMethod>(usual[0] ?? "recovery");
  const [choosing, setChoosing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const autoSent = useRef(false);

  const others = usual.filter((x) => x !== method);

  function pick(x: MfaMethod) {
    setMethod(x);
    setChoosing(false);
    setError(null);
  }

  async function verify(body: Record<string, unknown>) {
    setBusy(true);
    setError(null);
    try {
      await call("POST", "/auth/mfa/verify", { mfa_token: step.mfa_token, ...body });
      window.location.href = "/";
    } catch (err) {
      if (err instanceof ApiError && (err.code === "mfa_expired" || err.code === "mfa_locked")) onBack(err.message);
      else setError(messageOf(err, t.errors.generic));
      setBusy(false);
    }
  }

  async function sendEmail() {
    setBusy(true);
    setError(null);
    try {
      await call("POST", "/auth/mfa/email", { mfa_token: step.mfa_token });
      setSent(true);
    } catch (err) {
      if (err instanceof ApiError && err.code === "mfa_expired") onBack(err.message);
      else setError(messageOf(err, t.errors.generic));
    } finally {
      setBusy(false);
    }
  }

  async function usePasskey() {
    if (!step.passkey_options) return;
    setBusy(true);
    setError(null);
    try {
      await verify({ method: "passkey", credential: await getPasskey(step.passkey_options) });
    } catch (err) {
      setError(err instanceof PasskeyCancelled ? t.mfa.passkeys.cancelled : messageOf(err, t.errors.generic));
      setBusy(false);
    }
  }

  // E-mail alone: nothing else to choose, so the code is sent at once.
  useEffect(() => {
    const only = step.methods.filter((x) => x !== "recovery");
    if (only.length === 1 && only[0] === "email" && !autoSent.current) {
      autoSent.current = true;
      void sendEmail();
    }
  }, []);

  function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const code = String(new FormData(e.currentTarget).get("code") ?? "");
    void verify({ method, code });
  }

  return (
    <div className="form" id="mfa-step">
      <div>
        <h1>{m.title}</h1>
        <p className="muted" style={{ marginTop: 6, fontSize: 15 }}>
          {m.lede}
        </p>
      </div>
      {error && (
        <p className="alert" role="alert">
          <Icon name="alert" />
          {error}
        </p>
      )}
      {method === "passkey" ? (
        <div className="stack">
          <p className="muted">{m.passkeyText}</p>
          <button type="button" className="btn btn-block" id="mfa-passkey" onClick={usePasskey} disabled={busy}>
            {busy ? <span className="spinner" /> : <Icon name="key" />}
            {m.passkeyAction}
          </button>
        </div>
      ) : (
        <form className="stack" onSubmit={onSubmit} noValidate>
          {method === "email" && (
            <div className="stack">
              <p className="muted">{sent ? m.emailSent : m.emailText(step.email_hint ?? "")}</p>
              <button type="button" className="btn btn-ghost" id="mfa-send" onClick={sendEmail} disabled={busy}>
                <Icon name="mail" />
                {sent ? m.emailResend : m.emailSend}
              </button>
            </div>
          )}
          {method === "totp" && <p className="muted">{m.totpText}</p>}
          {method === "recovery" && <p className="muted">{m.recoveryText}</p>}
          <div className="field">
            <label htmlFor="mfa-code">{method === "recovery" ? m.recoveryLabel : t.mfa.code}</label>
            <input
              key={method}
              id="mfa-code"
              name="code"
              className="input"
              type="text"
              inputMode={method === "recovery" ? "text" : "numeric"}
              autoComplete="one-time-code"
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              maxLength={method === "recovery" ? 16 : 7}
              autoFocus
              required
            />
          </div>
          <button type="submit" className="btn btn-block" disabled={busy}>
            {busy && <span className="spinner" />}
            {m.submit}
          </button>
        </form>
      )}
      {others.length > 0 && (
        <div className="mfa-choose">
          <button
            type="button"
            className="link-btn"
            id="mfa-other"
            aria-expanded={choosing}
            aria-controls="mfa-methods"
            onClick={() => setChoosing(!choosing)}
          >
            {choosing ? m.otherHide : m.other}
          </button>
          {choosing && (
            <ul className="mfa-methods" id="mfa-methods" aria-label={m.method}>
              {others.map((x) => (
                <li key={x}>
                  <button type="button" data-value={x} onClick={() => pick(x)}>
                    <span className="mfa-key-icon" aria-hidden="true">
                      <Icon name={METHOD_ICON[x]} />
                    </span>
                    <span className="txt">
                      <strong>{m.methods[x]}</strong>
                      <span className="muted small">{m.methodHints[x as keyof typeof m.methodHints]}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {hasRecovery && method !== "recovery" && (
        <button
          type="button"
          className="link-btn mfa-recovery-link"
          id="mfa-recovery-link"
          onClick={() => pick("recovery")}
        >
          {m.recoveryLink}
        </button>
      )}
      {method === "recovery" && usual.length > 0 && (
        <button type="button" className="link-btn mfa-recovery-link" id="mfa-usual" onClick={() => pick(usual[0])}>
          {m.backToMethods}
        </button>
      )}
      <button type="button" className="btn btn-ghost btn-block" id="mfa-back" onClick={() => onBack()}>
        {m.back}
      </button>
    </div>
  );
}
