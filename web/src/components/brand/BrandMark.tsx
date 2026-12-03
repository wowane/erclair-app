"use client";

import { LogoMark, Wordmark } from "@/components/ui/Logo";
import { type Brand, DEFAULT_NAME, lockupOf } from "@/lib/brand";

import { useBrand } from "./BrandProvider";

/** The instance's symbol alone (empty states): its icon, else its logo, else the built-in one. */
export function BrandSymbol({ size = 64 }: { size?: number }) {
  const brand = useBrand();
  const src = brand.icon ?? brand.logo;
  return src ? <img src={src} alt="" className="brand-img" style={{ height: size }} /> : <LogoMark size={size} />;
}

/** The name as the instance writes it: erclair's two-tone wordmark, else plain. */
export function BrandName({ name }: { name?: string }) {
  const own = useBrand().name;
  const text = name ?? own;
  return text === DEFAULT_NAME ? <Wordmark /> : <span className="wordmark brand-name">{text}</span>;
}

/** Picture and name together. `dark`: it sits on a dark surface. `draft`: the admin's preview of unsaved choices. */
export function BrandPicture({ size, dark = false, draft }: { size: number; dark?: boolean; draft?: Brand }) {
  const saved = useBrand();
  const brand = draft ?? saved;
  const { src, named, wide } = lockupOf(brand, dark);
  if (!src) return <LogoMark size={size} />;
  // With no name beside it, the picture is what names the instance.
  return (
    <img
      src={src}
      alt={named ? "" : brand.name}
      className={wide ? "brand-img brand-img-wide" : "brand-img"}
      style={{ height: size }}
    />
  );
}

export function BrandLockup({ size, dark = false, draft }: { size: number; dark?: boolean; draft?: Brand }) {
  const saved = useBrand();
  const brand = draft ?? saved;
  return (
    <>
      <BrandPicture size={size} dark={dark} draft={draft} />
      {lockupOf(brand, dark).named && <BrandName name={brand.name} />}
    </>
  );
}
