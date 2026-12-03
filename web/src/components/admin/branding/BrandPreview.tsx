"use client";

import { BrandLockup } from "@/components/brand/BrandMark";
import { LogoMark, Wordmark } from "@/components/ui/Logo";
import { t } from "@/i18n";
import type { Brand } from "@/lib/brand";
import { paletteStyle } from "@/lib/themes";

/** A miniature of the sign-in page, the app and the footer in the draft's colours: nothing here is interactive. */
export function BrandPreview({ brand }: { brand: Brand }) {
  const c = t.branding.preview;
  return (
    <figure className="brand-preview" id="brand-preview" aria-label={c.title}>
      <figcaption>
        <strong>{c.title}</strong>
        <span className="muted small">{c.hint}</span>
      </figcaption>
      <div className="bp" data-theme={brand.theme} style={paletteStyle(brand.theme, brand.colors)}>
        <span className="bp-caption">{c.signIn}</span>
        <div className="bp-auth">
          <div className="bp-lockup">
            <BrandLockup size={36} dark draft={brand} />
          </div>
          <p>{brand.tagline || t.tagline}</p>
        </div>
        <span className="bp-caption">{c.app}</span>
        <div className="bp-app">
          <div className="bp-top">
            <BrandLockup size={22} dark draft={brand} />
          </div>
          <div className="bp-body">
            <span className="bp-pill">{c.pill}</span>
            <span className="bp-button">{c.button}</span>
          </div>
          <div className="bp-foot">
            {brand.footer_text && <span>{brand.footer_text}</span>}
            {brand.footer_links.length > 0 && (
              <span className="bp-links">
                {brand.footer_links.map((l) => (
                  <u key={`${l.label} ${l.url}`}>{l.label}</u>
                ))}
              </span>
            )}
            {brand.signature && (
              <span className="bp-signature">
                <LogoMark size={16} />
                <Wordmark />
              </span>
            )}
          </div>
        </div>
      </div>
    </figure>
  );
}
