"use client";

import { useEffect, useRef, useState } from "react";

import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { call, messageOf } from "@/lib/api/client";
import type { MailPreview } from "@/lib/api/types";

const same = (a: string, b: string) => a.trim() === b.trim();

export type MailKind = "invitation" | "reset";

const SETTING_KEY = { invitation: "invitation_email_html", reset: "reset_email_html" } as const;

/** Edits the HTML of one of the app's e-mails (the invitation, or the forgotten-password link). The editor always
 *  holds the message that will be sent (the built-in one when nothing was saved); the preview is rendered by the
 *  API, like the real send, in a sandboxed iframe. Placeholders sit in a collapsible "Insert" panel above the editor
 *  and preview; choosing one inserts it at the caret. One floating bar saves or discards. */
export function MailTemplateEditor({
  initial,
  kind = "invitation",
  bannerPath,
}: {
  initial: string;
  kind?: MailKind;
  /** The banner in use: the preview is rendered again when it changes. */
  bannerPath: string | null;
}) {
  const c = t.mailTemplates;
  const sfx = kind === "reset" ? "-reset" : ""; // ids stay unique when both editors are on the page
  const field = useRef<HTMLTextAreaElement>(null);
  const seq = useRef(0);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [base, setBase] = useState<MailPreview | null>(null); // built-in template + placeholders, once known
  const [saved, setSaved] = useState(initial);
  const [html, setHtml] = useState(initial);
  const [preview, setPreview] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  // Render the preview as the text changes; the first answer also brings the built-in template.
  useEffect(() => {
    const n = ++seq.current;
    const timer = setTimeout(
      async () => {
        try {
          const r = await call<MailPreview>("POST", "/admin/mail/template/preview", { html, kind });
          if (n !== seq.current) return;
          setPreview(r.html);
          setProblem(null);
          if (!base) {
            setBase(r);
            if (!initial.trim()) {
              setSaved(r.default_template);
              setHtml((h) => (h.trim() ? h : r.default_template));
            }
          }
        } catch (err) {
          if (n !== seq.current) return;
          setProblem(messageOf(err));
        }
      },
      base ? 300 : 0,
    );
    return () => clearTimeout(timer);
  }, [html, bannerPath]);

  function insert(placeholder: string) {
    const el = field.current;
    const token = `{{${placeholder}}}`;
    const start = el?.selectionStart ?? html.length;
    const end = el?.selectionEnd ?? html.length;
    setHtml(html.slice(0, start) + token + html.slice(end));
    setDone(false);
    requestAnimationFrame(() => {
      el?.focus();
      el?.setSelectionRange(start + token.length, start + token.length);
    });
  }

  async function save() {
    if (!base) return;
    setBusy(true);
    setError(null);
    try {
      // The built-in message is stored as "nothing": it keeps following the app's own wording.
      await call("PUT", "/admin/settings", { [SETTING_KEY[kind]]: same(html, base.default_template) ? null : html });
      setSaved(html);
      setDone(true);
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  const dirty = base !== null && !same(html, saved);
  const builtIn = base !== null && same(html, base.default_template);

  return (
    <div className="stack">
      {pickerOpen && (
        <ul className="ph-list" id={`mail-placeholders${sfx}`}>
          {(base?.placeholders ?? []).map((p) => (
            <li key={p}>
              <button
                type="button"
                className="ph-item"
                data-required={p === "link" || undefined}
                onClick={() => insert(p)}
              >
                <code>{`{{${p}}}`}</code>
                <small>{c.placeholderHelp[p] ?? ""}</small>
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="customize-grid">
        <div className="mail-pane">
          <div className="pane-bar">
            <span className="pane-title" id={`mail-template-label${sfx}`}>
              {c.editor}
            </span>
            <span className="pane-actions">
              <button
                type="button"
                className="btn btn-quiet btn-sm"
                aria-expanded={pickerOpen}
                aria-controls={`mail-placeholders${sfx}`}
                disabled={!base}
                onClick={() => setPickerOpen((v) => !v)}
              >
                {c.insert}
                <Icon name="chevronDown" />
              </button>
              <button
                type="button"
                className="btn btn-quiet btn-sm"
                disabled={!base || builtIn}
                onClick={() => base && setHtml(base.default_template)}
              >
                <Icon name="refresh" />
                {c.useBuiltIn}
              </button>
            </span>
          </div>
          <textarea
            id={`mail-template-html${sfx}`}
            ref={field}
            className="mail-editor"
            aria-labelledby={`mail-template-label${sfx}`}
            value={html}
            disabled={!base}
            spellCheck={false}
            autoCapitalize="none"
            onChange={(e) => {
              setHtml(e.target.value);
              setDone(false);
            }}
          />
          {problem && (
            <p className="alert alert-warn" role="alert" id={`mail-template-problem${sfx}`}>
              <Icon name="alert" />
              {problem}
            </p>
          )}
          <p className="tip muted small">
            <Icon name="info" />
            {c.rules}
          </p>
        </div>

        <div className="mail-pane">
          <div className="pane-bar">
            <span className="pane-title">{c.preview}</span>
            <span className="muted small">{kind === "reset" ? c.resetPreviewHint : c.previewHint}</span>
          </div>
          <div className="mail-frame">
            <div className="mail-frame-bar" aria-hidden="true">
              <i />
              <i />
              <i />
            </div>
            <iframe id={`mail-template-preview${sfx}`} title={c.preview} sandbox="" srcDoc={preview} />
          </div>
        </div>
      </div>

      {done && !dirty && (
        <p className="alert alert-ok" role="status">
          <Icon name="check" />
          {t.settings.general.saved}
        </p>
      )}
      {error && (
        <p className="alert" role="alert">
          <Icon name="alert" />
          {error}
        </p>
      )}

      {dirty && (
        <div className="savebar" role="status" id={`mail-template-savebar${sfx}`}>
          <span>{c.unsaved}</span>
          <div>
            <button type="button" className="btn btn-quiet" disabled={busy} onClick={() => setHtml(saved)}>
              {c.discard}
            </button>
            <button type="button" className="btn btn-accent" disabled={busy || problem !== null} onClick={save}>
              {busy && <span className="spinner" />}
              {c.save}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
