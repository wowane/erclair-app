"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";

import { t } from "@/i18n";
import { leavingTo } from "@/lib/leave";

/** While `when` is true, leaving the page asks first: the browser's own question when the tab is closed or reloaded,
 *  this dialog when a link of the app is followed. The browser's back button is not covered. */
export function LeaveGuard({
  when,
  title,
  body,
  confirmLabel,
}: {
  when: boolean;
  title: string;
  body: string;
  confirmLabel: string;
}) {
  const router = useRouter();
  const dialog = useRef<HTMLDialogElement>(null);
  const [destination, setDestination] = useState("");

  useEffect(() => {
    if (!when) return;
    const unload = (e: BeforeUnloadEvent) => e.preventDefault();
    // Captured on the window, before the link handles it: a prevented click navigates nowhere.
    const click = (e: MouseEvent) => {
      const a = e.target instanceof Element ? e.target.closest("a[href]") : null;
      if (!(a instanceof HTMLAnchorElement)) return;
      const link = { href: a.href, target: a.target, download: a.hasAttribute("download") };
      const to = leavingTo(e, link, window.location.href);
      if (to === null) return;
      e.preventDefault();
      setDestination(to);
      dialog.current?.showModal();
    };
    window.addEventListener("beforeunload", unload);
    window.addEventListener("click", click, true);
    return () => {
      window.removeEventListener("beforeunload", unload);
      window.removeEventListener("click", click, true);
    };
  }, [when]);

  return (
    <dialog ref={dialog} className="modal" id="leave-dialog">
      <div className="body">
        <h2>{title}</h2>
        <p className="muted">{body}</p>
      </div>
      <div className="actions">
        <button type="button" className="btn btn-ghost" onClick={() => dialog.current?.close()} autoFocus>
          {t.common.cancel}
        </button>
        <button
          type="button"
          className="btn btn-danger-solid"
          id="leave-confirm"
          onClick={() => {
            dialog.current?.close();
            router.push(destination);
          }}
        >
          {confirmLabel}
        </button>
      </div>
    </dialog>
  );
}
