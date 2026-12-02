"use client";

import { useRouter } from "next/navigation";

import { Icon } from "@/components/ui/Icon";
import { useAction } from "@/components/ui/useAction";
import { t } from "@/i18n";
import { call } from "@/lib/api/client";

/** The e-mail address is the only sign-in detail a person can change: the login is also their FTP username. */
export function EmailForm({ email }: { email: string | null }) {
  const router = useRouter();
  const { busy, done, run, fieldError, formError } = useAction();

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    if (await run(() => call("PUT", "/me/email", { email: String(form.get("email") ?? "").trim() || null }))) {
      router.refresh();
    }
  }

  const fieldErr = fieldError("email");

  return (
    <form className="card form" onSubmit={onSubmit} noValidate>
      <div>
        <h2>{t.account.emailTitle}</h2>
        <p className="muted small" style={{ marginTop: 4 }}>
          {t.account.emailHint}
        </p>
      </div>
      {(done || formError) && (
        <p className={`alert ${done ? "alert-ok" : ""}`} role={done ? "status" : "alert"}>
          <Icon name={done ? "check" : "alert"} />
          {done ? t.account.emailSaved : formError}
        </p>
      )}
      <div className="field">
        <label htmlFor="email">{t.account.emailLabel}</label>
        <input
          id="email"
          name="email"
          type="email"
          className="input"
          defaultValue={email ?? ""}
          placeholder={t.account.emailPlaceholder}
          autoComplete="email"
          aria-invalid={!!fieldErr}
        />
        {fieldErr && <span className="error">{fieldErr}</span>}
      </div>
      <div className="row" style={{ justifyContent: "flex-end" }}>
        <button type="submit" className="btn" disabled={busy}>
          {busy && <span className="spinner" />}
          {t.account.submit}
        </button>
      </div>
    </form>
  );
}
