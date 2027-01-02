"use client";

import { useState } from "react";

import { CopyField } from "@/components/ui/CopyField";
import { Icon } from "@/components/ui/Icon";
import { useAction } from "@/components/ui/useAction";
import { t } from "@/i18n";
import { call } from "@/lib/api/client";
import type { User } from "@/lib/api/types";
import { suggestLogin } from "@/lib/join";

const MIN_PASSWORD = 10;

type Done = { user: User; credentials: { ftp_password: string } };

/** Sign-up through an e-mailed link (`path`: the invitation or the open sign-up it belongs to, in the API): the person
 *  picks their name, login and password; the account is created and signed in. The FTP password is generated and
 *  shown once, on the last screen. */
export function AcceptForm({ path, email, name = "" }: { path: string; email: string; name?: string }) {
  const { busy, error, run, fail, fieldError } = useAction();
  const [show, setShow] = useState(false);
  const [done, setDone] = useState<Done | null>(null);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const password = String(form.get("password") ?? "");
    if (password.length < MIN_PASSWORD) {
      fail({ message: t.join.tooShort, field: "password" });
      return;
    }
    await run(async () =>
      setDone(
        await call<Done>("POST", `${path}/accept`, {
          name: form.get("name"),
          login: form.get("login"),
          password,
        }),
      ),
    );
  }

  if (done)
    return (
      <div className="stack" id="join-done" aria-live="polite">
        <div>
          <h1>{t.join.welcomeTitle}</h1>
          <p className="muted" style={{ marginTop: 6, fontSize: 15 }}>
            {t.join.welcomeText}
          </p>
        </div>
        <div className="ftp-fields">
          <CopyField k={t.join.ftpUser} value={done.user.login} />
          <CopyField k={t.join.ftpPassword} value={done.credentials.ftp_password} fresh />
        </div>
        <button type="button" className="btn" id="join-open" onClick={() => (window.location.href = "/")}>
          {t.join.open}
        </button>
      </div>
    );

  const err = fieldError;
  // What no input below can show: a failure without a field, or about the address, which cannot be changed here.
  const banner = error && !["name", "login", "password"].includes(error.field ?? "") ? error.message : null;

  return (
    <form className="form" onSubmit={onSubmit} noValidate>
      {banner && (
        <p className="alert" role="alert" id="join-error">
          <Icon name="alert" />
          {banner}
        </p>
      )}
      <div className="field">
        <label htmlFor="name">{t.join.name}</label>
        <input
          id="name"
          name="name"
          className="input"
          defaultValue={name}
          autoComplete="name"
          required
          minLength={2}
          aria-invalid={!!err("name")}
        />
        {err("name") && <span className="error">{err("name")}</span>}
      </div>
      <div className="field">
        <label htmlFor="login">{t.join.login}</label>
        <input
          id="login"
          name="login"
          className="input"
          defaultValue={suggestLogin(email)}
          autoComplete="username"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          required
          aria-invalid={!!err("login")}
        />
        {err("login") ? (
          <span className="error">{err("login")}</span>
        ) : (
          <span className="hint">{t.join.loginHint}</span>
        )}
      </div>
      <div className="field">
        <label htmlFor="password">{t.join.password}</label>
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
            aria-invalid={!!err("password")}
          />
          <button type="button" className="input-eye" onClick={() => setShow((v) => !v)} aria-pressed={show}>
            <Icon name={show ? "eyeOff" : "eye"} label={show ? t.login.hidePassword : t.login.showPassword} />
          </button>
        </div>
        {err("password") ? (
          <span className="error">{err("password")}</span>
        ) : (
          <span className="hint">{t.join.passwordHint}</span>
        )}
      </div>
      <button type="submit" className="btn" disabled={busy}>
        {busy && <span className="spinner" />}
        {t.join.submit}
      </button>
    </form>
  );
}
