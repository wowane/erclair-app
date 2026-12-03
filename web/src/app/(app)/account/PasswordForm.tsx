"use client";

import { Icon } from "@/components/ui/Icon";
import { useAction } from "@/components/ui/useAction";
import { t } from "@/i18n";
import { call } from "@/lib/api/client";

export function PasswordForm() {
  const { busy, done, run, fail, fieldError, formError } = useAction();

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const formEl = e.currentTarget;
    const form = new FormData(formEl);
    if (form.get("new_password") !== form.get("confirm")) {
      fail({ message: t.errors.passwordsMismatch, field: "confirm" });
      return;
    }
    const changed = await run(() =>
      call("POST", "/auth/password", {
        current_password: form.get("current_password"),
        new_password: form.get("new_password"),
      }),
    );
    if (changed) formEl.reset();
  }

  const fieldErr = fieldError;

  return (
    <form className="card form" onSubmit={onSubmit} noValidate>
      <div>
        <h2>{t.account.changeTitle}</h2>
        <p className="muted small" style={{ marginTop: 4 }}>
          {t.account.changeHint}
        </p>
      </div>
      {(done || formError) && (
        <p className={`alert ${done ? "alert-ok" : ""}`} role={done ? "status" : "alert"}>
          <Icon name={done ? "check" : "alert"} />
          {done ? t.account.updated : formError}
        </p>
      )}
      <div className="field">
        <label htmlFor="current_password">{t.account.current}</label>
        <input
          id="current_password"
          name="current_password"
          type="password"
          className="input"
          autoComplete="current-password"
          aria-invalid={!!fieldErr("current_password")}
          required
        />
        {fieldErr("current_password") && <span className="error">{fieldErr("current_password")}</span>}
      </div>
      <div className="field">
        <label htmlFor="new_password">{t.account.next}</label>
        <input
          id="new_password"
          name="new_password"
          type="password"
          className="input"
          autoComplete="new-password"
          minLength={10}
          aria-invalid={!!fieldErr("new_password")}
          required
        />
        {fieldErr("new_password") && <span className="error">{fieldErr("new_password")}</span>}
      </div>
      <div className="field">
        <label htmlFor="confirm">{t.account.confirm}</label>
        <input
          id="confirm"
          name="confirm"
          type="password"
          className="input"
          autoComplete="new-password"
          aria-invalid={!!fieldErr("confirm")}
          required
        />
        {fieldErr("confirm") && <span className="error">{fieldErr("confirm")}</span>}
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
