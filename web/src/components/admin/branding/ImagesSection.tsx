"use client";

import { useRef } from "react";

import { ConfirmButton } from "@/components/ui/ConfirmButton";
import { Icon } from "@/components/ui/Icon";
import { LogoMark } from "@/components/ui/Logo";
import { useAction } from "@/components/ui/useAction";
import { t } from "@/i18n";
import { call } from "@/lib/api/client";
import type { Brand } from "@/lib/brand";
import { type BrandImage, renderBrandImage } from "@/lib/brandImage";
import { toast } from "@/lib/toast";

import { Section } from "./Section";
import { ShownToggle } from "./ShownToggle";

const SLOTS: { slot: BrandImage; field: "logo" | "logo_dark" | "icon" }[] = [
  { slot: "logo", field: "logo" },
  { slot: "logo-dark", field: "logo_dark" },
  { slot: "icon", field: "icon" },
];

/** The instance's pictures. Unlike the rest of the page, an upload applies at once. */
export function ImagesSection({
  pictures,
  onChange,
  logoName,
  onLogoName,
}: {
  pictures: Brand;
  onChange: (next: Brand) => void;
  logoName: boolean;
  onLogoName: (value: boolean) => void;
}) {
  const c = t.branding.images;
  return (
    <Section id="brand-images" title={c.title} hint={c.hint}>
      <ul className="asset-list">
        {SLOTS.map(({ slot, field }) => (
          <Asset key={slot} slot={slot} path={pictures[field]} fallback={pictures.logo} onChange={onChange} />
        ))}
      </ul>
      {(pictures.logo || pictures.logo_dark) && (
        <ShownToggle
          id="brand-logo-name"
          label={c.showName}
          hint={c.showNameHint}
          value={logoName}
          onChange={onLogoName}
        />
      )}
    </Section>
  );
}

function Asset({
  slot,
  path,
  fallback,
  onChange,
}: {
  slot: BrandImage;
  path: string | null;
  /** The logo: what the dark variant shows when it has none of its own. */
  fallback: string | null;
  onChange: (next: Brand) => void;
}) {
  const c = t.branding.images;
  const copy = c.slots[slot];
  const picker = useRef<HTMLInputElement>(null);
  const { busy, error, run, fail } = useAction();
  const shown = path ?? (slot === "logo-dark" ? fallback : null);

  async function upload(file: File) {
    let image: string;
    try {
      image = await renderBrandImage(file, slot);
    } catch {
      fail({ message: c.unreadable, field: "file" }); // found here: nothing is sent
      return;
    }
    await run(async () => {
      onChange(await call<Brand>("PUT", `/admin/branding/${slot}`, { image }));
      toast.success(c.saved);
    });
  }

  return (
    <li className="asset" id={`asset-${slot}`}>
      <div className={slot === "logo-dark" ? "asset-view is-dark" : "asset-view"}>
        {shown ? <img src={shown} alt="" /> : <LogoMark size={44} />}
      </div>
      <div className="asset-info">
        <strong>{copy.label}</strong>
        <span className="muted small">{copy.hint}</span>
        {!path && <span className="muted small">{slot === "logo-dark" && fallback ? c.none : c.builtIn}</span>}
        {error && (
          <span className="error" role="alert" data-field={error.field}>
            <Icon name="alert" />
            {error.message}
          </span>
        )}
      </div>
      <div className="asset-actions">
        <input
          ref={picker}
          type="file"
          accept="image/png,image/jpeg,image/webp,image/svg+xml"
          hidden
          id={`asset-${slot}-file`}
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (file) upload(file);
          }}
        />
        <button type="button" className="btn btn-ghost btn-sm" disabled={busy} onClick={() => picker.current?.click()}>
          {busy && <span className="spinner" />}
          {path ? c.replace : c.choose}
        </button>
        {path && (
          <ConfirmButton
            className="btn btn-quiet btn-sm"
            id={`asset-${slot}-remove`}
            title={c.removeTitle(copy.label)}
            body={c.removeBody}
            confirmLabel={c.remove}
            danger
            onConfirm={async () => onChange(await call<Brand>("DELETE", `/admin/branding/${slot}`))}
          >
            {c.remove}
          </ConfirmButton>
        )}
      </div>
    </li>
  );
}
