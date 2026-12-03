"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { BrandSymbol } from "@/components/brand/BrandMark";
import { ConfirmButton } from "@/components/ui/ConfirmButton";
import { CopyField } from "@/components/ui/CopyField";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { call, failureOf, messageOf } from "@/lib/api/client";
import type { Invitation, InvitationResult, InvitationStatus } from "@/lib/api/types";
import { ago } from "@/lib/format";

const PILL: Record<InvitationStatus, string> = {
  pending: "pill-live",
  expired: "pill-warn",
  accepted: "pill-soft",
  revoked: "pill-off",
};

/** Invitations of the instance: list, invite (round + opens a dialog), send again, revoke.
 *  The link of an invitation is only known when it is created or sent again: it is shown once, in the dialog. */
export function InvitationsPanel({
  initial,
  mailReady,
  showList,
  onChange,
}: {
  initial: Invitation[];
  mailReady: boolean;
  /** The list is the Invitations tab; the round + and its dialog stay available on the other tab too. */
  showList: boolean;
  onChange?: (items: Invitation[]) => void;
}) {
  const i = t.invitations;
  const dialog = useRef<HTMLDialogElement>(null);
  const [items, setItems] = useState(initial);
  const [result, setResult] = useState<InvitationResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ message: string; field?: string } | null>(null);
  const [listError, setListError] = useState<string | null>(null);

  const update = (next: (list: Invitation[]) => Invitation[]) =>
    setItems((list) => {
      const out = next(list);
      onChange?.(out);
      return out;
    });
  const upsert = (inv: Invitation) =>
    update((list) => [inv, ...list.filter((x) => x.id !== inv.id)].sort((a, b) => order(a.status) - order(b.status)));

  function open() {
    setResult(null);
    setError(null);
    dialog.current?.showModal();
  }

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setError(null);
    try {
      const r = await call<InvitationResult>("POST", "/admin/invitations", {
        email: form.get("email"),
        name: form.get("name") || null,
      });
      upsert(r.invitation);
      setResult(r);
    } catch (err) {
      setError(failureOf(err));
    } finally {
      setBusy(false);
    }
  }

  async function resend(inv: Invitation) {
    setListError(null);
    try {
      const r = await call<InvitationResult>("POST", `/admin/invitations/${inv.id}/resend`);
      upsert(r.invitation);
      setResult(r);
      dialog.current?.showModal();
    } catch (err) {
      setListError(messageOf(err));
    }
  }

  async function revoke(inv: Invitation) {
    await call("DELETE", `/admin/invitations/${inv.id}`);
    update((list) => list.map((x) => (x.id === inv.id ? { ...x, status: "revoked" } : x)));
  }

  const fieldError = (f: string) => (error?.field === f ? error.message : null);

  return (
    <section className="stack" aria-label={i.title} id="invitations">
      <button type="button" className="btn fab" id="invite-photographer" onClick={open} title={i.invite}>
        <Icon name="plus" />
        <span className="btn-label">{i.invite}</span>
      </button>

      {showList && !mailReady && (
        <p className="alert alert-warn invite-note" role="note">
          <Icon name="info" />
          <span>
            {i.noMail} <Link href="/admin/settings/email">{i.setUpMail}</Link>
          </span>
        </p>
      )}
      {showList && listError && (
        <p className="alert" role="alert">
          <Icon name="alert" />
          {listError}
        </p>
      )}

      {!showList ? null : items.length === 0 ? (
        <div className="card empty">
          <BrandSymbol size={64} />
          <h3>{i.emptyTitle}</h3>
          <p>{i.emptyText}</p>
          <button type="button" className="btn" onClick={open}>
            <Icon name="mail" />
            {i.invite}
          </button>
        </div>
      ) : (
        <ul className="card invites" id="invitation-list">
          {items.map((inv) => (
            <li key={inv.id} data-status={inv.status} data-email={inv.email}>
              <span className="who">
                <strong>{inv.email}</strong>
                <span className="muted small">
                  {inv.status === "accepted"
                    ? i.acceptedOn(ago(inv.accepted_at))
                    : [
                        inv.last_sent_at ? i.sent(ago(inv.last_sent_at)) : i.notSent,
                        inv.status === "pending" ? i.expires(ago(inv.expires_at)) : null,
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                </span>
              </span>
              <span className={`pill ${PILL[inv.status]}`}>{i.status[inv.status]}</span>
              {(inv.status === "pending" || inv.status === "expired") && (
                <span className="acts">
                  <button type="button" className="btn btn-ghost" data-action="resend" onClick={() => resend(inv)}>
                    <Icon name="refresh" />
                    {i.resend}
                  </button>
                  <ConfirmButton
                    className="btn btn-quiet"
                    icon="trash"
                    title={i.revokeTitle}
                    body={i.revokeBody(inv.email)}
                    confirmLabel={i.revokeConfirm}
                    danger
                    onConfirm={() => revoke(inv)}
                  >
                    {i.revoke}
                  </ConfirmButton>
                </span>
              )}
            </li>
          ))}
        </ul>
      )}

      <dialog ref={dialog} className="modal" id="invite-dialog" onClose={() => setError(null)}>
        {result ? (
          <>
            <div className="body" aria-live="polite">
              <h2>{i.dialogTitle}</h2>
              <p className={`alert ${result.email.status === "failed" ? "alert-warn" : "alert-ok"}`}>
                <Icon name={result.email.status === "failed" ? "alert" : "check"} />
                <span>
                  {result.email.status === "sent"
                    ? i.result.sent(result.invitation.email)
                    : result.email.status === "failed"
                      ? i.result.failed
                      : i.result.linkOnly}
                </span>
              </p>
              {result.email.status === "failed" && <p className="muted small">{result.email.message}</p>}
              <div className="stack" style={{ gap: 6 }}>
                <strong>{i.result.linkTitle}</strong>
                <CopyField
                  k={i.result.linkTitle}
                  value={result.link}
                  display={<span className="mono">{result.link}</span>}
                  fresh
                />
                <p className="muted small">{i.result.linkHint(ago(result.invitation.expires_at))}</p>
              </div>
            </div>
            <div className="actions">
              <button type="button" className="btn btn-ghost" onClick={() => setResult(null)}>
                {i.result.another}
              </button>
              <button type="button" className="btn" onClick={() => dialog.current?.close()}>
                {i.result.done}
              </button>
            </div>
          </>
        ) : (
          <form onSubmit={submit} noValidate>
            <div className="body">
              <h2>{i.dialogTitle}</h2>
              {!mailReady && <p className="muted small">{i.noMail}</p>}
              {error && !error.field && (
                <p className="alert" role="alert">
                  <Icon name="alert" />
                  {error.message}
                </p>
              )}
              <div className="field">
                <label htmlFor="invite-email">{i.email}</label>
                <input
                  id="invite-email"
                  name="email"
                  type="email"
                  className="input"
                  placeholder={i.emailPlaceholder}
                  autoComplete="off"
                  autoCapitalize="none"
                  spellCheck={false}
                  required
                  autoFocus
                  aria-invalid={!!fieldError("email")}
                />
                {fieldError("email") && <span className="error">{fieldError("email")}</span>}
              </div>
              <div className="field">
                <label htmlFor="invite-name">{i.name}</label>
                <input
                  id="invite-name"
                  name="name"
                  className="input"
                  placeholder={i.namePlaceholder}
                  autoComplete="off"
                />
              </div>
              <Link href="/admin/new" className="small muted" style={{ textDecoration: "underline" }}>
                {i.createByHand}
              </Link>
            </div>
            <div className="actions">
              <button type="button" className="btn btn-ghost" onClick={() => dialog.current?.close()} disabled={busy}>
                {t.common.cancel}
              </button>
              <button type="submit" className="btn" disabled={busy}>
                {busy && <span className="spinner" />}
                {mailReady ? i.send : i.createLink}
              </button>
            </div>
          </form>
        )}
      </dialog>
    </section>
  );
}

const order = (s: InvitationStatus) => ({ pending: 0, expired: 1, accepted: 2, revoked: 3 })[s];
