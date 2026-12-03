"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { call, messageOf } from "@/lib/api/client";
import type { LoginStep, User } from "@/lib/api/types";

import { MfaStep } from "./MfaStep";

export function LoginForm({ canReset }: { canReset: boolean }) {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [show, setShow] = useState(false);
  const [step, setStep] = useState<LoginStep | null>(null);
  const loginRef = useRef<HTMLInputElement>(null);

  // Focus the field on desktop only: on a phone the keyboard would cover the page before it is read.
  useEffect(() => {
    if (window.matchMedia("(hover: hover) and (pointer: fine)").matches) loginRef.current?.focus();
  }, []);

  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      const answer = await call<{ user: User } | LoginStep>("POST", "/auth/login", {
        login: form.get("login"),
        password: form.get("password"),
      });
      if ("mfa_required" in answer) {
        setStep(answer); // the password was right: a second factor answers before the session opens
        setBusy(false);
        return;
      }
      window.location.href = "/";
    } catch (err) {
      setError(messageOf(err, t.errors.generic));
      setBusy(false);
    }
  }

  if (step) {
    return (
      <MfaStep
        step={step}
        onBack={(message) => {
          setStep(null);
          setError(message ?? null);
        }}
      />
    );
  }

  return (
    <form className="form" onSubmit={onSubmit} noValidate>
      {error && (
        <p className="alert" role="alert">
          <Icon name="alert" />
          {error}
        </p>
      )}
      <div className="field">
        <label htmlFor="login">{t.login.login}</label>
        <div className="input-prefix">
          <Icon name="user" />
          <input
            ref={loginRef}
            id="login"
            name="login"
            type="text"
            className="input"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            autoComplete="username"
            enterKeyHint="next"
            required
          />
        </div>
      </div>
      <div className="field">
        <label htmlFor="password">{t.login.password}</label>
        <div className="input-prefix has-suffix">
          <Icon name="lock" />
          <input
            id="password"
            name="password"
            type={show ? "text" : "password"}
            className="input"
            autoComplete="current-password"
            enterKeyHint="go"
            required
          />
          <button type="button" className="input-eye" onClick={() => setShow((v) => !v)} aria-pressed={show}>
            <Icon name={show ? "eyeOff" : "eye"} label={show ? t.login.hidePassword : t.login.showPassword} />
          </button>
        </div>
        {canReset && (
          <Link href="/forgot-password" className="small muted forgot-link" id="forgot-link">
            {t.login.forgot}
          </Link>
        )}
      </div>
      <button type="submit" className="btn btn-block" disabled={busy}>
        {busy && <span className="spinner" />}
        {t.login.submit}
      </button>
    </form>
  );
}
