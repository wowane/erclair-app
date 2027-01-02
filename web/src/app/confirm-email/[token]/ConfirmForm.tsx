"use client";

import Link from "next/link";

import { AuthHeading } from "@/components/shell/AuthHeading";
import { Icon } from "@/components/ui/Icon";
import { useAction } from "@/components/ui/useAction";
import { t } from "@/i18n";
import { call } from "@/lib/api/client";

/** One button: opening the link changes nothing by itself, since mail filters open links too. */
export function ConfirmForm({ token, email, app }: { token: string; email: string; app: string }) {
  const { busy, done, error, run } = useAction();

  if (done)
    return (
      <div className="stack" id="change-done" aria-live="polite">
        <AuthHeading title={t.emailChange.doneTitle} lede={t.emailChange.doneText(email)} />
        <Link href="/account" className="btn">
          {t.emailChange.toAccount}
        </Link>
      </div>
    );

  return (
    <div className="stack">
      <AuthHeading title={t.emailChange.heading} lede={t.emailChange.lede(email, app)} />
      {error && (
        <p className="alert" role="alert">
          <Icon name="alert" />
          {error.message}
        </p>
      )}
      <button
        type="button"
        className="btn"
        id="change-confirm"
        disabled={busy}
        onClick={() => run(() => call("POST", `/public/email-change/${encodeURIComponent(token)}`))}
      >
        {busy && <span className="spinner" />}
        {t.emailChange.confirm}
      </button>
      <p className="muted small">{t.emailChange.notYou}</p>
    </div>
  );
}
