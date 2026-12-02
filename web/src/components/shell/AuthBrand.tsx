import { BrandName, BrandPicture } from "@/components/brand/BrandMark";
import { t } from "@/i18n";
import { type Brand, lockupOf } from "@/lib/brand";

/** The brand panel of the signed-out pages (sign-in, invitation, password reset). */
export function AuthBrand({ brand }: { brand: Brand }) {
  const named = lockupOf(brand, true).named;
  return (
    <aside className="auth-brand on-brand">
      <div className="auth-hero">
        <div className="auth-lockup">
          <div className="auth-symbol" aria-hidden={named || undefined}>
            <BrandPicture size={64} dark />
          </div>
          {named && <BrandName />}
        </div>
        <div className="auth-copy">
          <p className="tagline">{brand.tagline || t.tagline}</p>
        </div>
      </div>
      <p className="auth-foot">{t.login.foot}</p>
    </aside>
  );
}
