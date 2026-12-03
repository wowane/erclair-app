"use client";

import Link from "next/link";

import { AuthHeading } from "@/components/shell/AuthHeading";
import { Icon } from "@/components/ui/Icon";
import { useAction } from "@/components/ui/useAction";
import { t } from "@/i18n";
import { call } from "@/lib/api/client";

/** Asks for the link. The answer is the same whoever types what: nothing here says whether an account exists. */
export function ForgotForm() {
  const { busy, done, formError, fieldError, run } = useAction();

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const identifier = String(new FormData(e.currentTarget).get("identifier") ?? "").trim();
    if (identifier) await run(() => call("POST", "/public/password-reset", { identifier }));
  }

  if (done)
    return (
      <div className="stack" id="forgot-sent" aria-live="polite">
        <AuthHeading title={t.forgot.sentTitle} lede={t.forgot.sentText} />
        <Link href="/login" className="btn">
          {t.forgot.back}
        </Link>
      </div>
    );

  const problem = formError ?? fieldError("identifier");
  return (
    <form className="form" onSubmit={onSubmit} noValidate>
      {problem && (
        <p className="alert" role="alert">
          <Icon name="alert" />
          {problem}
        </p>
      )}
      <div className="field">
        <label htmlFor="identifier">{t.forgot.field}</label>
        <div className="input-prefix">
          <Icon name="user" />
          <input
            id="identifier"
            name="identifier"
            type="text"
            className="input"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            autoComplete="username"
            required
          />
        </div>
      </div>
      <button type="submit" className="btn btn-block" disabled={busy}>
        {busy && <span className="spinner" />}
        {t.forgot.submit}
      </button>
      <Link href="/login" className="small muted">
        {t.forgot.back}
      </Link>
    </form>
  );
}
