"use client";

import { useRef, useState } from "react";

import { Avatar } from "@/components/ui/Avatar";
import { useSheetDismiss } from "@/components/ui/useSheetDismiss";
import { t } from "@/i18n";
import type { PublicProfile } from "@/lib/api/types";

import { PhotographerCard } from "./PhotographerCard";

/** "Photos by Inès Moreau" in the hero. With a profile it is a button that opens the photographer's card
 *  (a bottom sheet on a phone); without one it stays plain text. */
export function Byline({ name, profile }: { name: string; profile: PublicProfile | null }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [closing, setClosing] = useState(false);
  useSheetDismiss(dialog);
  // The sheet eases in, so it eases out too: play the exit, then really close the <dialog>.
  function close() {
    const el = dialog.current;
    if (!el?.open || closing) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return el.close();
    setClosing(true);
  }
  function open() {
    const el = dialog.current;
    if (!el) return;
    el.showModal();
    el.scrollTop = 0; // focusing "Close" scrolls a long card to its end: start from the photographer
  }
  if (!profile) return <p className="guest-by">{t.guest.by(name)}</p>;
  return (
    <>
      <button type="button" id="guest-byline" className="guest-byline" onClick={open} aria-haspopup="dialog">
        <Avatar user={profile} className="guest-byline-avatar" />
        <span>{t.guest.by(name)}</span>
      </button>
      <dialog
        ref={dialog}
        id="guest-card"
        className={`modal guest-card-modal${closing ? " is-closing" : ""}`}
        aria-label={t.guest.aboutPhotographer(name)}
        onClose={() => setClosing(false)}
        onClick={(e) => e.target === e.currentTarget && close()}
        onCancel={(e) => {
          e.preventDefault(); // Escape: same exit as the button
          close();
        }}
        onAnimationEnd={(e) => {
          if (closing && e.target === e.currentTarget) {
            setClosing(false);
            dialog.current?.close();
          }
        }}
      >
        <div className="body">
          <PhotographerCard profile={profile} heading={<h2>{name}</h2>} />
        </div>
        <div className="actions">
          <button type="button" className="btn" onClick={close} autoFocus>
            {t.guest.close}
          </button>
        </div>
      </dialog>
    </>
  );
}
