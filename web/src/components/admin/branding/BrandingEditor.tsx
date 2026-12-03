"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Icon } from "@/components/ui/Icon";
import { LeaveGuard } from "@/components/ui/LeaveGuard";
import { useAction } from "@/components/ui/useAction";
import { t } from "@/i18n";
import { call } from "@/lib/api/client";
import type { InstanceSetting } from "@/lib/api/types";
import type { Brand } from "@/lib/brand";
import { changesOf, type Draft, draftOf, previewOf } from "@/lib/brandingDraft";
import { toast } from "@/lib/toast";

import { BrandPreview } from "./BrandPreview";
import { FooterSection } from "./FooterSection";
import { ImagesSection } from "./ImagesSection";
import { Section } from "./Section";
import { TextField } from "./TextField";
import { ThemeSection } from "./ThemeSection";

/** The instance's identity: texts, colours and footer are drafted here, previewed, then published together from one
 *  floating bar (they change what everyone sees); pictures apply as they are uploaded. */
export function BrandingEditor({ settings, brand }: { settings: InstanceSetting[]; brand: Brand }) {
  const c = t.branding;
  const router = useRouter();
  const [saved, setSaved] = useState(() => draftOf(settings));
  const [draft, setDraft] = useState(saved);
  const [pictures, setPictures] = useState(brand);
  const { busy, run, reset, fieldError, formError } = useAction();
  const changes = changesOf(draft, saved);
  const dirty = Object.keys(changes).length > 0;

  const change = (patch: Partial<Draft>) => {
    setDraft((d) => ({ ...d, ...patch }));
    reset();
  };

  async function publish(e: React.FormEvent) {
    e.preventDefault();
    await run(async () => {
      const next = await call<{ settings: InstanceSetting[] }>("PUT", "/admin/settings", changes);
      const published = draftOf(next.settings);
      setSaved(published);
      setDraft(published);
      toast.success(c.saved);
      router.refresh(); // the layout reads the identity again: the app around this page changes at once
    });
  }

  function picturesChanged(next: Brand) {
    setPictures(next);
    router.refresh();
  }

  return (
    <form className="brand-editor" onSubmit={publish} noValidate id="branding">
      <div className="brand-grid">
        <div className="stack">
          <Section id="brand-identity" title={c.identity.title} hint={c.identity.hint}>
            <TextField
              id="brand-name"
              label={c.identity.name}
              hint={c.identity.nameHint}
              placeholder="erclair"
              maxLength={40}
              value={draft.name}
              error={fieldError("brand_name")}
              onChange={(name) => change({ name })}
            />
            <TextField
              id="brand-tagline"
              label={c.identity.tagline}
              hint={c.identity.taglineHint}
              placeholder={t.tagline}
              maxLength={120}
              value={draft.tagline}
              error={fieldError("brand_tagline")}
              onChange={(tagline) => change({ tagline })}
            />
          </Section>
          <ImagesSection
            pictures={pictures}
            onChange={picturesChanged}
            logoName={draft.logoName}
            onLogoName={(logoName) => change({ logoName })}
          />
          <ThemeSection draft={draft} onChange={change} error={fieldError("theme_colors")} />
          <FooterSection draft={draft} onChange={change} fieldError={fieldError} />
        </div>
        <BrandPreview brand={previewOf(draft, pictures)} />
      </div>
      {formError && (
        <p className="alert" role="alert">
          <Icon name="alert" />
          {formError}
        </p>
      )}
      <LeaveGuard when={dirty} title={c.leave.title} body={c.leave.body} confirmLabel={c.leave.confirm} />
      {dirty && (
        <div className="savebar" id="branding-savebar">
          <span role="status">{c.unsaved}</span>
          <div>
            <button type="button" className="btn btn-quiet" disabled={busy} onClick={() => change(saved)}>
              {c.discard}
            </button>
            <button type="submit" className="btn btn-accent" disabled={busy}>
              {busy && <span className="spinner" />}
              {c.save}
            </button>
          </div>
        </div>
      )}
    </form>
  );
}
