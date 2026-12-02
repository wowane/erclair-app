"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { call, messageOf } from "@/lib/api/client";

export function UnlockForm({ slug }: { slug: string }) {
  const router = useRouter();
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await call("POST", `/public/albums/${slug}/unlock`, { password });
      router.refresh(); // the cookie is set: the server now renders the photos
    } catch (err) {
      setError(messageOf(err, t.errors.generic));
      setBusy(false);
    }
  }

  return (
    <form className="form" onSubmit={submit} id="unlock">
      <div className="field">
        <label htmlFor="album-password">{t.guest.password}</label>
        <div className="input-prefix has-suffix">
          <Icon name="lock" />
          <input
            id="album-password"
            className="input"
            type={show ? "text" : "password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="off"
            autoCapitalize="none"
            aria-invalid={Boolean(error)}
            required
            autoFocus
          />
          <button type="button" className="input-eye" onClick={() => setShow((s) => !s)} aria-pressed={show}>
            <Icon name={show ? "eyeOff" : "eye"} label={show ? t.login.hidePassword : t.login.showPassword} />
          </button>
        </div>
      </div>
      {error && (
        <p className="alert" role="alert">
          <Icon name="alert" />
          {error}
        </p>
      )}
      <button type="submit" className="btn btn-block" disabled={busy || !password}>
        {busy && <span className="spinner" />}
        {t.guest.unlock}
      </button>
    </form>
  );
}
