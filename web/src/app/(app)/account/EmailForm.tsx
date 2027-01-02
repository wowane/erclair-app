"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Icon } from "@/components/ui/Icon";
import { useAction } from "@/components/ui/useAction";
import { t } from "@/i18n";
import { call } from "@/lib/api/client";

/** The e-mail address is the only sign-in detail a person can change: the login is also their FTP username.
 *  A new one is used once the link sent to it is followed (`pending`), when the instance can send e-mail. */
export function EmailForm({ email }: { email: string | null }) {
  const router = useRouter();
  const { busy, done, run, fieldError, formError } = useAction();
  const [pending, setPending] = useState(false);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const email = String(form.get("email") ?? "").trim() || null;
    const saved = await run(async () =>
      setPending((await call<{ pending: boolean }>("PUT", "/me/email", { email })).pending),
    );
    if (saved) router.refresh();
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
        <p
          className={`alert ${done ? "alert-ok" : ""}`}
          role={done ? "status" : "alert"}
          id={done ? "email-saved" : undefined}
          data-pending={done ? pending : undefined}
        >
          <Icon name={done ? "check" : "alert"} />
          {done ? (pending ? t.account.emailPending : t.account.emailSaved) : formError}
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
