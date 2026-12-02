"use client";

import { useEffect, useRef, useState } from "react";

import { Icon } from "./Icon";

/** A "⋯" button opening a small menu of secondary actions (`.menu-item` children).
 *  The menu stays mounted while closed (hidden with `visibility`), so a confirmation dialog an item
 *  opens keeps living after the menu closes. Closes on a second click, Escape, a click elsewhere or
 *  as soon as an item is chosen. */
export function MoreMenu({ id, label, children }: { id: string; label: string; children: React.ReactNode }) {
  const root = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);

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

  return (
    <div className="more" ref={root}>
      <button
        ref={trigger}
        type="button"
        id={id}
        className="btn btn-ghost btn-icon more-trigger"
        aria-expanded={open}
        aria-controls={`${id}-menu`}
        title={label}
        onClick={() => setOpen((v) => !v)}
      >
        <Icon name="more" label={label} />
      </button>
      <div
        id={`${id}-menu`}
        className="more-menu"
        data-open={open || undefined}
        onClick={(e) => {
          if ((e.target as Element).closest(".menu-item")) setOpen(false);
        }}
      >
        {children}
      </div>
    </div>
  );
}
