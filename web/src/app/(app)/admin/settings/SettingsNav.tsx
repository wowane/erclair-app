"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { Icon, type IconName } from "@/components/ui/Icon";
import { t } from "@/i18n";

/** The sections of the admin space. A new one is a route under `settings/`, an entry here and its copy. */
const SECTIONS: { slug: string; label: string; icon: IconName }[] = [
  { slug: "state", label: t.settings.sections.state, icon: "live" },
  { slug: "general", label: t.settings.sections.general, icon: "settings" },
  { slug: "photographers", label: t.settings.sections.photographers, icon: "users" },
  { slug: "customize", label: t.settings.sections.customize, icon: "palette" },
  { slug: "email", label: t.settings.sections.email, icon: "mail" },
  { slug: "analytics", label: t.settings.sections.analytics, icon: "chart" },
  { slug: "audit", label: t.settings.sections.audit, icon: "key" },
];

/** Side rail on wide screens, scrollable pills on phones (see `.subnav` in globals.css). */
export function SettingsNav() {
  const pathname = usePathname();
  return (
    <nav className="subnav" aria-label={t.settings.nav}>
      {SECTIONS.map((s) => {
        const href = `/admin/settings/${s.slug}`;
        return (
          <Link
            key={s.slug}
            href={href}
            id={`settings-${s.slug}`}
            aria-current={pathname === href ? "page" : undefined}
          >
            <Icon name={s.icon} />
            {s.label}
          </Link>
        );
      })}
    </nav>
  );
}
