"use client";

import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { MAX_FOOTER_LINKS } from "@/lib/brand";
import type { Draft, LinkRow } from "@/lib/brandingDraft";

import { Section } from "./Section";
import { ShownToggle } from "./ShownToggle";
import { TextField } from "./TextField";

export function FooterSection({
  draft,
  onChange,
  fieldError,
}: {
  draft: Draft;
  onChange: (patch: Partial<Draft>) => void;
  fieldError: (field: string) => string | null;
}) {
  const c = t.branding.footer;
  const linksError = fieldError("footer_links");
  const patch = (id: number, next: Partial<LinkRow>) =>
    onChange({ links: draft.links.map((l) => (l.id === id ? { ...l, ...next } : l)) });
  const add = () =>
    onChange({
      links: [...draft.links, { id: Math.max(-1, ...draft.links.map((l) => l.id)) + 1, label: "", url: "" }],
    });

  return (
    <Section id="brand-footer" title={c.title} hint={c.hint}>
      <TextField
        id="footer-text-input"
        label={c.text}
        placeholder={c.textPlaceholder}
        maxLength={160}
        value={draft.footerText}
        error={fieldError("footer_text")}
        onChange={(footerText) => onChange({ footerText })}
      />
      <fieldset className="link-editor">
        <legend className="setting-label">{c.links}</legend>
        <p className="muted small">{c.linksHint}</p>
        {draft.links.map((l, i) => (
          <div className="link-edit" key={l.id}>
            <input
              className="input"
              aria-label={`${c.linkLabel} ${i + 1}`}
              placeholder={c.linkLabel}
              maxLength={40}
              value={l.label}
              aria-invalid={!!linksError}
              onChange={(e) => patch(l.id, { label: e.target.value })}
            />
            <input
              className="input"
              type="url"
              inputMode="url"
              autoCapitalize="none"
              spellCheck={false}
              aria-label={`${c.linkUrl} ${i + 1}`}
              placeholder={c.linkUrlPlaceholder}
              maxLength={300}
              value={l.url}
              aria-invalid={!!linksError}
              onChange={(e) => patch(l.id, { url: e.target.value })}
            />
            <button
              type="button"
              className="btn btn-quiet btn-icon"
              aria-label={c.remove(i + 1)}
              title={c.remove(i + 1)}
              onClick={() => onChange({ links: draft.links.filter((x) => x.id !== l.id) })}
            >
              <Icon name="close" />
            </button>
          </div>
        ))}
        {linksError && (
          <span className="error" role="alert">
            {linksError}
          </span>
        )}
        {draft.links.length < MAX_FOOTER_LINKS && (
          <button type="button" className="btn btn-ghost btn-sm link-add" id="footer-add-link" onClick={add}>
            <Icon name="plus" />
            {c.add}
          </button>
        )}
      </fieldset>
      <ShownToggle
        id="footer-signature"
        label={c.signature}
        hint={c.signatureHint}
        value={draft.signature}
        onChange={(signature) => onChange({ signature })}
      />
    </Section>
  );
}
