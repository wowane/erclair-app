import type { IconName } from "@/components/ui/Icon";

import type { ProfileLink } from "@/lib/api/types";

/** The kinds of link a photographer can add. The kind picks the logo and what a tap does; the API normalises the
 *  value per kind (kind list: api contact.py `CLEANERS`), so only http(s), tel:, mailto: and wa.me links are built. */
export const LINK_KINDS = [
  "phone",
  "email",
  "whatsapp",
  "website",
  "instagram",
  "facebook",
  "x",
  "tiktok",
  "youtube",
  "linkedin",
] as const;
export type LinkKind = (typeof LINK_KINDS)[number];

export const MAX_LINKS = 8;

/** `tel:` link: digits and a leading "+" only, so a typed "06 12 34 56 78" dials. */
export const telHref = (phone: string) => `tel:${phone.replace(/[^\d+]/g, "")}`;

/** The address as people read it: no scheme, no "www.", no trailing slash. */
export const websiteLabel = (url: string) => url.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "");

/** `wa.me/<international number>`: digits only, a leading "00" meaning "+". */
export const whatsappHref = (phone: string) => `https://wa.me/${phone.replace(/[^\d]/g, "").replace(/^00/, "")}`;

type Spec = {
  icon: IconName;
  href: (value: string) => string;
  /** What the guest reads under the title. */
  label: (value: string) => string;
  external: boolean;
};

const handle = (base: string) => (v: string) => `${base}${encodeURIComponent(v)}`;
const at = (v: string) => `@${v}`;
const site = { href: (v: string) => v, label: websiteLabel, external: true };

export const LINK_SPECS: Record<LinkKind, Spec> = {
  phone: { icon: "phone", href: telHref, label: (v) => v, external: false },
  email: { icon: "mail", href: (v) => `mailto:${v}`, label: (v) => v, external: false },
  whatsapp: { icon: "whatsapp", href: whatsappHref, label: (v) => v, external: true },
  website: { icon: "globe", ...site },
  instagram: { icon: "instagram", href: handle("https://www.instagram.com/"), label: at, external: true },
  facebook: { icon: "facebook", ...site },
  x: { icon: "x", href: handle("https://x.com/"), label: at, external: true },
  tiktok: {
    icon: "tiktok",
    href: (v) => `https://www.tiktok.com/@${encodeURIComponent(v)}`,
    label: at,
    external: true,
  },
  youtube: { icon: "youtube", ...site },
  linkedin: { icon: "linkedin", ...site },
};

/** Links the card can show: a kind this build does not know (an older client) is skipped rather than broken. */
export const knownLinks = (links: ProfileLink[]) =>
  links.filter((l): l is ProfileLink & { kind: LinkKind } => l.kind in LINK_SPECS);

/** What the form shows for a stored value: handles are typed with their "@". */
export const editValue = (l: ProfileLink) => (["instagram", "x", "tiktok"].includes(l.kind) ? `@${l.value}` : l.value);
