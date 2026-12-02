"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Icon } from "@/components/ui/Icon";
import { useAction } from "@/components/ui/useAction";
import { t } from "@/i18n";
import { call } from "@/lib/api/client";
import type { User } from "@/lib/api/types";
import { editValue, LINK_KINDS, LINK_SPECS, type LinkKind, MAX_LINKS } from "@/lib/profile";

const BIO_MAX = 300;

type Values = { name: string; bio: string };
type Row = { id: number; kind: LinkKind; value: string };
let rowId = 0;
const values = (u: User): Values => ({ name: u.name, bio: u.bio ?? "" });
/** The first kind not used yet, so "add" proposes something new (phone, then e-mail, then website…). */
const nextKind = (cur: Row[]): LinkKind => LINK_KINDS.find((k) => !cur.some((l) => l.kind === k)) ?? "website";
const rows = (u: User): Row[] => u.links.map((l) => ({ id: ++rowId, kind: l.kind as LinkKind, value: editValue(l) }));

/** Name and public profile: what guests see of the photographer on a shared album. The login is not here: it is
 *  also the camera's FTP username and cannot change. */
export function ProfileForm({ user }: { user: User }) {
  const router = useRouter();
  const { busy, done, run, fieldError, formError } = useAction();
  const [v, setV] = useState(() => values(user));
  const [links, setLinks] = useState(() => rows(user));
  const bind = (key: keyof Values) => ({
    name: key,
    value: v[key],
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) =>
      setV((cur) => ({ ...cur, [key]: e.target.value })),
  });
  async function onSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const value = (key: keyof Values) => v[key].trim();
    await run(async () => {
      const saved = await call<{ user: User }>("PUT", "/me/profile", {
        name: value("name"),
        bio: value("bio") || null,
        links: links.map((l) => ({ kind: l.kind, value: l.value.trim() })).filter((l) => l.value),
      });
      setV(values(saved.user));
      setLinks(rows(saved.user)); // what the API kept: "studio.fr" becomes "https://studio.fr"
      router.refresh();
    });
  }

  const err = (field: string) => {
    const message = fieldError(field);
    return message && (t.errors.byField[field as keyof typeof t.errors.byField] ?? message);
  };
  const [picking, setPicking] = useState<number | null>(null); // the row whose icon picker is open
  const [dragging, setDragging] = useState<number | null>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const move = (id: number, to: number) =>
    setLinks((cur) => {
      const from = cur.findIndex((l) => l.id === id);
      if (from < 0 || to < 0 || to >= cur.length || from === to) return cur;
      const next = [...cur];
      next.splice(to, 0, next.splice(from, 1)[0]);
      return next;
    });
  /** Dragging the handle: the row follows the pointer over its neighbours. */
  const onDrag = (e: React.PointerEvent, id: number) => {
    if (dragging !== id) return;
    const over = document.elementFromPoint(e.clientX, e.clientY)?.closest<HTMLElement>("li[data-link-id]");
    if (!over || !listRef.current?.contains(over)) return;
    const target = links.findIndex((l) => l.id === Number(over.dataset.linkId));
    move(id, target);
  };
  const setLink = (i: number, patch: Partial<Row>) =>
    setLinks((cur) => cur.map((l, j) => (j === i ? { ...l, ...patch } : l)));

  return (
    <form id="profile-form" className="card form" onSubmit={onSubmit} noValidate>
      <div>
        <h2>{t.account.profileTitle}</h2>
        <p className="muted small" style={{ marginTop: 4 }}>
          {t.account.profileHint}
        </p>
      </div>
      {(done || formError) && (
        <p className={`alert ${done ? "alert-ok" : ""}`} role={done ? "status" : "alert"}>
          <Icon name={done ? "check" : "alert"} />
          {done ? t.account.profileSaved : formError}
        </p>
      )}
      <div className="field">
        <label htmlFor="profile-name">{t.account.nameLabel}</label>
        <input
          id="profile-name"
          {...bind("name")}
          className="input"
          autoComplete="name"
          maxLength={120}
          aria-invalid={!!err("name")}
        />
        {err("name") && <span className="error">{err("name")}</span>}
        <span className="hint muted small">{t.account.loginNote}</span>
      </div>
      <div className="field">
        <label htmlFor="profile-bio">{t.account.bioLabel}</label>
        <textarea
          id="profile-bio"
          {...bind("bio")}
          className="input"
          rows={3}
          maxLength={BIO_MAX}
          placeholder={t.account.bioPlaceholder}
          aria-invalid={!!err("bio")}
        />
        <span className="hint muted small" style={{ textAlign: "right" }}>
          {t.account.bioCount(v.bio.length, BIO_MAX)}
        </span>
        {err("bio") && <span className="error">{err("bio")}</span>}
      </div>
      <div className="field">
        <span id="profile-links-label" className="share-label">
          {t.account.linksLabel}
        </span>
        <span className="hint muted small">{t.account.linksHint}</span>
        <ul className="link-rows" aria-labelledby="profile-links-label" ref={listRef}>
          {links.map((l, i) => (
            <li key={l.id} data-link-id={l.id} className={`link-row${dragging === l.id ? " is-dragging" : ""}`}>
              <button
                type="button"
                className="link-grip"
                aria-label={t.account.linkMove}
                onPointerDown={(e) => {
                  e.currentTarget.setPointerCapture(e.pointerId);
                  setDragging(l.id);
                }}
                onPointerMove={(e) => onDrag(e, l.id)}
                onPointerUp={() => setDragging(null)}
                onPointerCancel={() => setDragging(null)}
                onKeyDown={(e) => {
                  if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
                  e.preventDefault();
                  move(l.id, i + (e.key === "ArrowUp" ? -1 : 1));
                }}
              >
                <Icon name="grip" />
              </button>
              <button
                type="button"
                className="link-logo"
                aria-label={t.account.linkType}
                aria-expanded={picking === l.id}
                title={t.links.kinds[l.kind]}
                onClick={() => setPicking((cur) => (cur === l.id ? null : l.id))}
              >
                <Icon name={LINK_SPECS[l.kind].icon} />
              </button>
              <input
                className="input link-value"
                aria-label={t.account.linkValue}
                aria-invalid={!!err("links")}
                value={l.value}
                onChange={(e) => setLink(i, { value: e.target.value })}
                placeholder={t.links.placeholders[l.kind]}
                inputMode={l.kind === "phone" || l.kind === "whatsapp" ? "tel" : l.kind === "email" ? "email" : "url"}
                autoCapitalize="none"
                autoCorrect="off"
                spellCheck={false}
              />
              <button
                type="button"
                className="btn btn-ghost btn-sm link-remove"
                aria-label={t.account.linkRemove}
                onClick={() => setLinks((cur) => cur.filter((_, j) => j !== i))}
              >
                <Icon name="close" />
              </button>
              {picking === l.id && (
                <div className="link-picker" role="radiogroup" aria-label={t.account.linkType}>
                  {LINK_KINDS.map((k) => (
                    <button
                      key={k}
                      type="button"
                      role="radio"
                      aria-checked={l.kind === k}
                      aria-label={t.links.kinds[k]}
                      title={t.links.kinds[k]}
                      className="link-option"
                      data-kind={k}
                      onClick={() => {
                        setLink(i, { kind: k });
                        setPicking(null);
                      }}
                    >
                      <Icon name={LINK_SPECS[k].icon} />
                    </button>
                  ))}
                </div>
              )}
            </li>
          ))}
        </ul>
        {err("links") && <span className="error">{err("links")}</span>}
        <div>
          <button
            type="button"
            id="profile-link-add"
            className="btn btn-ghost btn-sm"
            disabled={links.length >= MAX_LINKS}
            onClick={() => setLinks((cur) => [...cur, { id: ++rowId, kind: nextKind(cur), value: "" }])}
          >
            <Icon name="plus" />
            {t.account.linkAdd}
          </button>
          {links.length >= MAX_LINKS && <span className="hint muted small"> {t.account.linksMax(MAX_LINKS)}</span>}
        </div>
      </div>
      <p className="muted small">{t.account.profilePreview}</p>
      <div className="row" style={{ justifyContent: "flex-end" }}>
        <button type="submit" className="btn" disabled={busy}>
          {busy && <span className="spinner" />}
          {t.account.submit}
        </button>
      </div>
    </form>
  );
}
