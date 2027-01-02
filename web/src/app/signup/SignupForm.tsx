"use client";

import Link from "next/link";

import { AuthHeading } from "@/components/shell/AuthHeading";
import { Icon } from "@/components/ui/Icon";
import { useAction } from "@/components/ui/useAction";
import { t } from "@/i18n";
import { call } from "@/lib/api/client";

/** Asks for the link that confirms the address. The answer is the same when the address has an account already (no
 *  message leaves then), so the last screen tells everyone what to do in that case. */
export function SignupForm() {
  const { busy, done, formError, fieldError, run } = useAction();

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const email = String(new FormData(e.currentTarget).get("email") ?? "").trim();
    await run(() => call("POST", "/public/signup", { email }));
  }

  if (done)
    return (
      <div className="stack" id="signup-sent" aria-live="polite">
        <AuthHeading title={t.signup.sentTitle} lede={t.signup.sentText} />
        <p className="small muted">
          {t.signup.alreadyText} <Link href="/forgot-password">{t.signup.alreadyReset}</Link>
        </p>
        <Link href="/login" className="btn">
          {t.signup.back}
        </Link>
      </div>
    );

  const wrong = fieldError("email");
  return (
    <form className="form" onSubmit={onSubmit} noValidate>
      {formError && (
        <p className="alert" role="alert">
          <Icon name="alert" />
          {formError}
        </p>
      )}
      <div className="field">
        <label htmlFor="email">{t.signup.email}</label>
        <input
          id="email"
          name="email"
          type="email"
          className="input"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          autoComplete="email"
          enterKeyHint="send"
          maxLength={320}
          required
          aria-invalid={!!wrong}
        />
        {wrong ? <span className="error">{wrong}</span> : <span className="hint">{t.signup.emailHint}</span>}
      </div>
      <button type="submit" className="btn btn-block" disabled={busy}>
        {busy && <span className="spinner" />}
        {t.signup.submit}
      </button>
      <Link href="/login" className="small muted">
        {t.signup.back}
      </Link>
    </form>
  );
}
