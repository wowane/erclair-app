"use client";

import Link from "next/link";
import { useState } from "react";

import { AuthHeading } from "@/components/shell/AuthHeading";
import { Icon } from "@/components/ui/Icon";
import { useAction } from "@/components/ui/useAction";
import { t } from "@/i18n";
import { call } from "@/lib/api/client";

const MIN_PASSWORD = 10;

/** Chooses the new password. It does not sign in: the person goes back to the login page. */
export function ResetForm({ token }: { token: string }) {
  const { busy, done, error, fail, fieldError, run } = useAction();
  const [show, setShow] = useState(false);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const password = String(form.get("password") ?? "");
    if (password.length < MIN_PASSWORD) return fail({ message: t.reset.tooShort, field: "password" });
    if (password !== form.get("confirm")) return fail({ message: t.reset.mismatch, field: "confirm" });
    // The API names its field `new_password`; the page shows the problem under the first input.
    await run(() => call("POST", `/public/password-reset/${encodeURIComponent(token)}`, { new_password: password }));
  }

  if (done)
    return (
      <div className="stack" id="reset-done" aria-live="polite">
        <AuthHeading title={t.reset.doneTitle} lede={t.reset.doneText} />
        <Link href="/login" className="btn">
          {t.reset.toLogin}
        </Link>
      </div>
    );

  const passwordError = fieldError("password") ?? fieldError("new_password");
  return (
    <form className="form" onSubmit={onSubmit} noValidate>
      {error && !error.field && (
        <p className="alert" role="alert">
          <Icon name="alert" />
          {error.message}
        </p>
      )}
      <div className="field">
        <label htmlFor="password">{t.reset.password}</label>
        <div className="input-prefix has-suffix">
          <Icon name="lock" />
          <input
            id="password"
            name="password"
            type={show ? "text" : "password"}
            className="input"
            autoComplete="new-password"
            minLength={MIN_PASSWORD}
            required
            aria-invalid={!!passwordError}
          />
          <button type="button" className="input-eye" onClick={() => setShow((v) => !v)} aria-pressed={show}>
            <Icon name={show ? "eyeOff" : "eye"} label={show ? t.login.hidePassword : t.login.showPassword} />
          </button>
        </div>
        {passwordError ? <span className="error">{passwordError}</span> : <span className="hint">{t.reset.hint}</span>}
      </div>
      <div className="field">
        <label htmlFor="confirm">{t.reset.confirm}</label>
        <div className="input-prefix">
          <Icon name="lock" />
          <input
            id="confirm"
            name="confirm"
            type={show ? "text" : "password"}
            className="input"
            autoComplete="new-password"
            required
            aria-invalid={!!fieldError("confirm")}
          />
        </div>
        {fieldError("confirm") && <span className="error">{fieldError("confirm")}</span>}
      </div>
      <button type="submit" className="btn btn-block" disabled={busy}>
        {busy && <span className="spinner" />}
        {t.reset.submit}
      </button>
    </form>
  );
}
