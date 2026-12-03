"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { type RefObject, useLayoutEffect, useRef } from "react";
import { BrandLockup } from "@/components/brand/BrandMark";
import { useBrand } from "@/components/brand/BrandProvider";
import { Icon, type IconName } from "@/components/ui/Icon";
import { t } from "@/i18n";
import type { User } from "@/lib/api/types";
import { GO_NEXT, GO_PREV } from "@/lib/transitions";
import { AccountMenu } from "./AccountMenu";
import { SiteFooter } from "./SiteFooter";

type NavItem = { href: string; label: string; icon: IconName };

/** A glass lens under a navigation's current link: it lands there on first paint, then slides
 *  to the next current link on every route change. Without it (no JS yet, no current link) the
 *  link's own `aria-current` style shows instead. */
function useLens(ref: RefObject<HTMLElement | null>, pathname: string) {
  useLayoutEffect(() => {
    const nav = ref.current;
    if (!nav) return;
    const place = () => {
      const item = nav.querySelector<HTMLElement>('a[aria-current="page"]');
      if (!item?.offsetWidth) {
        delete nav.dataset.lens;
        return;
      }
      nav.style.setProperty("--lens-x", `${item.offsetLeft}px`);
      nav.style.setProperty("--lens-w", `${item.offsetWidth}px`);
      nav.dataset.lens = "";
    };
    place();
    const frame = requestAnimationFrame(() => {
      nav.dataset.lensMotion = "";
    });
    const observer = new ResizeObserver(place);
    observer.observe(nav);
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
    };
  }, [ref, pathname]);
}

export function AppShell({ user, children }: { user: User; children: React.ReactNode }) {
  const pathname = usePathname();
  const brand = useBrand();
  const navRef = useRef<HTMLElement>(null);
  const tabsRef = useRef<HTMLElement>(null);
  useLens(navRef, pathname);
  useLens(tabsRef, pathname);

  const admin = user.role === "admin";
  // Until a second factor is set up (when required), the account page is the only one that answers.
  const locked = user.mfa_setup_required === true;
  const nav: NavItem[] = locked
    ? []
    : admin
      ? [{ href: "/admin/settings", label: t.nav.settings, icon: "settings" }]
      : [
          { href: "/space", label: t.nav.mySpace, icon: "camera" },
          { href: "/albums", label: t.nav.albums, icon: "image" },
          { href: "/space/imports", label: t.nav.journal, icon: "clock" },
        ];
  // The phone's tab bar: what a photographer reaches for while shooting.
  const tabs: NavItem[] = locked
    ? []
    : admin
      ? nav
      : [
          { href: "/space", label: t.nav.live, icon: "live" },
          { href: "/albums", label: t.nav.albums, icon: "image" },
          { href: "/space/camera", label: t.nav.device, icon: "camera" },
        ];

  // Administration covers every /admin page (photographers, their pages, settings).
  const matches = (href: string) =>
    pathname === href ||
    pathname.startsWith(`${href}/`) ||
    (href === "/admin/settings" && pathname.startsWith("/admin"));
  // The most specific entry wins: /space/imports is "Journal", not also "My space".
  const activeOf = (routes: NavItem[]) =>
    routes.filter((n) => matches(n.href)).sort((a, b) => b.href.length - a.href.length)[0]?.href;
  const currentIn = (routes: NavItem[]) => {
    const active = activeOf(routes);
    return (href: string) =>
      (routes.some((n) => n.href === href) ? href === active : matches(href)) ? "page" : undefined;
  };
  const current = currentIn(nav);
  const currentTab = currentIn(tabs);
  // Which way a tap moves the page: along the tabs' order, or back up from a sub-page (an album) to its tab.
  const directionIn = (routes: NavItem[]) => {
    const from = routes.findIndex((n) => n.href === activeOf(routes));
    return (href: string): string[] | undefined => {
      const to = routes.findIndex((n) => n.href === href);
      if (from < 0 || to < 0) return undefined;
      return [to === from ? (pathname === href ? "" : GO_PREV) : to > from ? GO_NEXT : GO_PREV].filter(Boolean);
    };
  };
  const tabMove = directionIn(tabs);
  const navMove = directionIn(nav);

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <Link href="/" className="topbar-brand" aria-label={t.common.home(brand.name)}>
            <BrandLockup size={30} dark />
          </Link>
          <nav aria-label={t.nav.main} ref={navRef}>
            <span className="lens" aria-hidden="true" />
            {nav.map((n) => (
              <Link
                key={n.href}
                href={n.href}
                className="nav-link"
                aria-current={current(n.href)}
                transitionTypes={navMove(n.href)}
              >
                <Icon name={n.icon} />
                {n.label}
              </Link>
            ))}
          </nav>
          <div className="topbar-user">
            {/* Account and sign-out live behind the avatar, keeping the main navigation short. */}
            <AccountMenu user={user} />
          </div>
        </div>
      </header>
      <div className="app-body">{children}</div>
      <SiteFooter version={user.api_version} />
      <nav className="tabbar" aria-label={t.nav.main} hidden={tabs.length < 2} ref={tabsRef}>
        <span className="lens" aria-hidden="true" />
        {tabs.map((n) => (
          <Link key={n.href} href={n.href} aria-current={currentTab(n.href)} transitionTypes={tabMove(n.href)}>
            <Icon name={n.icon} />
            {n.label}
          </Link>
        ))}
      </nav>
    </div>
  );
}
