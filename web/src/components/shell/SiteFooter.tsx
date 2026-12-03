"use client";

import { BrandLockup } from "@/components/brand/BrandMark";
import { useBrand } from "@/components/brand/BrandProvider";
import { LogoMark, SITE_URL, Wordmark } from "@/components/ui/Logo";
import { t } from "@/i18n";

/** The foot of every page: the instance's own text and links, then the erclair signature linking to its website
 *  (unless the admin hid it), and for a signed-in user the API version. `lead` introduces whoever signs
 *  ("Shared with"). */
export function SiteFooter({ lead, version }: { lead?: string; version?: string }) {
  const brand = useBrand();
  const extra = brand.footer_text || brand.footer_links.length > 0;
  return (
    <footer className="site-foot">
      {extra && (
        <div className="site-extra">
          {brand.footer_text && <span id="footer-text">{brand.footer_text}</span>}
          {brand.footer_links.length > 0 && (
            <ul className="site-links" id="footer-links">
              {brand.footer_links.map((l) => (
                <li key={`${l.label} ${l.url}`}>
                  <a href={l.url} target="_blank" rel="noopener noreferrer">
                    {l.label}
                  </a>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {lead && <span>{lead}</span>}
      {brand.signature ? (
        <a
          id="site-link"
          className="site-link"
          href={SITE_URL}
          target="_blank"
          rel="noopener noreferrer"
          aria-label={t.footer.site}
          title={t.footer.site}
        >
          <LogoMark size={20} />
          <Wordmark />
        </a>
      ) : (
        // "Shared with" still needs a name to point to.
        lead && (
          <span className="site-link">
            <BrandLockup size={20} dark={false} />
          </span>
        )
      )}
      {version && (
        <span id="api-version" className="site-version">
          {/^\d/.test(version) ? `v${version}` : version}
        </span>
      )}
    </footer>
  );
}
