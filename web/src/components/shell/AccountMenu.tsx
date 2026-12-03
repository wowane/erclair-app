"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { Avatar } from "@/components/ui/Avatar";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { call } from "@/lib/api/client";
import type { User } from "@/lib/api/types";

/** The signed-in user's avatar, opening a small menu: who is signed in, their account, sign out.
 *  Closes on a second click, Escape, a click elsewhere or when following its link. */
export function AccountMenu({ user }: { user: User }) {
  const pathname = usePathname();
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const onAccount = pathname === "/account" || pathname.startsWith("/account/");

  useEffect(() => {
    if (!open) return;
    const onPointer = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setOpen(false);
      trigger.current?.focus();
    };
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  async function logout() {
    setLeaving(true);
    await call("POST", "/auth/logout").catch(() => {});
    window.location.href = "/login";
  }

  return (
    <div className="account" ref={root}>
      <button
        ref={trigger}
        type="button"
        id="account-trigger"
        className="account-trigger"
        aria-expanded={open}
        aria-controls="account-menu"
        data-current={onAccount || undefined}
        onClick={() => setOpen((v) => !v)}
        title={t.nav.accountMenu}
      >
        <span className="who">
          <strong>{user.name}</strong>
          <span className="muted small">{user.login}</span>
        </span>
        <Avatar user={user} />
        <Icon name="chevronDown" className="account-caret" />
        <span className="sr-only">{t.nav.accountMenu}</span>
      </button>
      {open && (
        <div id="account-menu" className="account-menu">
          <div className="account-menu-head">
            <Avatar user={user} large />
            <span className="account-menu-who">
              <strong>{user.name}</strong>
              <span className="muted small">{user.email ?? user.login}</span>
            </span>
          </div>
          <Link
            href="/account"
            className="account-menu-item"
            aria-current={onAccount ? "page" : undefined}
            onClick={() => setOpen(false)}
          >
            <Icon name="user" />
            {t.nav.account}
          </Link>
          <button type="button" id="sign-out" className="account-menu-item is-out" onClick={logout} disabled={leaving}>
            <Icon name="logout" />
            {t.common.signOut}
          </button>
        </div>
      )}
    </div>
  );
}
