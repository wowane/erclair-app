"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useBrand } from "@/components/brand/BrandProvider";
import { CopyField } from "@/components/ui/CopyField";
import { Icon } from "@/components/ui/Icon";
import { useAction } from "@/components/ui/useAction";
import { t } from "@/i18n";
import { call, copyText } from "@/lib/api/client";
import type { User } from "@/lib/api/types";
import { toast } from "@/lib/toast";

type Created = { user: User; credentials: { web_password: string; ftp_password: string } };

export function CreateUserForm() {
  const [name, setName] = useState("");
  const brand = useBrand();
  const { busy, error, run, fieldError } = useAction();
  const [created, setCreated] = useState<Created | null>(null);

  // A failure that belongs to no field floats above the form; field errors stay next to their field.
  useEffect(() => {
    if (error && !error.field) toast.error(error.message);
  }, [error]);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    await run(async () =>
      setCreated(
        await call<Created>("POST", "/admin/users", {
          name: form.get("name"),
          login: form.get("login"),
          email: form.get("email") || null,
        }),
      ),
    );
  }

  if (created) {
    const { user, credentials } = created;
    const welcome = t.newUser.welcome({
      app: brand.name,
      name: user.name,
      url: `${window.location.origin}/login`,
      login: user.login,
      web: credentials.web_password,
      ftp: credentials.ftp_password,
    });
    return (
      <section className="card creds stack" aria-live="polite">
        <p className="alert alert-ok">
          <Icon name="check" />
          <span>{t.newUser.created(user.name)}</span>
        </p>
        <div>
          <h2>{t.newUser.credsTitle}</h2>
          <p className="muted small" style={{ marginTop: 4 }}>
            {t.newUser.credsHint}
          </p>
        </div>
        <div className="ftp-fields">
          <CopyField k={t.newUser.login} value={user.login} />
          <CopyField k={t.newUser.webPassword} value={credentials.web_password} fresh />
          <CopyField k={t.newUser.ftpPassword} value={credentials.ftp_password} fresh />
        </div>
        <div className="row">
          <CopyAll text={welcome} />
          <Link href={`/admin/users/${user.id}`} className="btn btn-ghost">
            {t.newUser.openSpace}
          </Link>
          <button
            type="button"
            className="btn btn-quiet"
            onClick={() => {
              setCreated(null);
              setName("");
            }}
          >
            <Icon name="plus" />
            {t.newUser.another}
          </button>
        </div>
      </section>
    );
  }

  const err = fieldError;

  return (
    <form className="card form" onSubmit={onSubmit} noValidate>
      <div className="field">
        <label htmlFor="name">{t.newUser.name}</label>
        <input
          id="name"
          name="name"
          className="input"
          required
          minLength={2}
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder={t.newUser.namePlaceholder}
          aria-invalid={!!err("name")}
          autoFocus
        />
        {err("name") && <span className="error">{err("name")}</span>}
      </div>
      <div className="field">
        <label htmlFor="login">{t.newUser.login}</label>
        <input
          id="login"
          name="login"
          className="input"
          required
          minLength={3}
          autoCapitalize="none"
          spellCheck={false}
          placeholder={t.newUser.loginPlaceholder}
          aria-invalid={!!err("login")}
        />
        {err("login") ? (
          <span className="error">{err("login")}</span>
        ) : (
          <span className="hint">{t.newUser.loginHint}</span>
        )}
      </div>
      <div className="field">
        <label htmlFor="email">{t.newUser.email}</label>
        <input
          id="email"
          name="email"
          type="email"
          className="input"
          placeholder={t.newUser.emailPlaceholder}
          aria-invalid={!!err("email")}
        />
        {err("email") ? (
          <span className="error">{err("email")}</span>
        ) : (
          <span className="hint">{t.newUser.emailHint}</span>
        )}
      </div>
      <p className="small muted">{t.newUser.autoPasswords}</p>
      <div className="row" style={{ justifyContent: "flex-end" }}>
        <Link href="/admin/settings/photographers" className="btn btn-ghost">
          {t.common.cancel}
        </Link>
        <button type="submit" className="btn" disabled={busy}>
          {busy && <span className="spinner" />}
          {t.newUser.submit}
        </button>
      </div>
    </form>
  );
}

function CopyAll({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      className="btn"
      onClick={async () => {
        await copyText(text);
        setDone(true);
        setTimeout(() => setDone(false), 1800);
      }}
    >
      <Icon name={done ? "check" : "copy"} />
      {done ? t.common.copied : t.newUser.copyWelcome}
    </button>
  );
}
