"use client";

import { useEffect, useRef } from "react";

import { t } from "@/i18n";
import { dismiss, type ToastItem, useToasts } from "@/lib/toast";

import { Icon, type IconName } from "./Icon";

const ICON: Record<ToastItem["kind"], IconName> = { error: "alert", success: "check", info: "info" };

function Toast({ item }: { item: ToastItem }) {
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const left = useRef(item.ms);
  const since = useRef(0);

  const start = () => {
    since.current = Date.now();
    timer.current = setTimeout(() => dismiss(item.id), left.current);
  };
  const pause = () => {
    clearTimeout(timer.current);
    left.current -= Date.now() - since.current;
  };

  useEffect(() => {
    start();
    return () => clearTimeout(timer.current);
  }, []);

  return (
    <div
      className="toast"
      data-kind={item.kind}
      role={item.kind === "error" ? "alert" : "status"}
      style={{ "--toast-ms": `${item.ms}ms` } as React.CSSProperties}
      onMouseEnter={pause}
      onMouseLeave={start}
      onFocus={pause}
      onBlur={start}
    >
      <span className="toast-icon" aria-hidden="true">
        <Icon name={ICON[item.kind]} />
      </span>
      <p className="toast-text">{item.message}</p>
      <button type="button" className="toast-close" onClick={() => dismiss(item.id)} aria-label={t.toast.dismiss}>
        <Icon name="close" />
      </button>
      <span className="toast-timer" aria-hidden="true" />
    </div>
  );
}

/** Where toasts land. A popover, so it sits in the top layer: above modal dialogs, which would hide a plain fixed box. */
export function Toaster() {
  const items = useToasts();
  const host = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = host.current;
    if (!el || typeof el.showPopover !== "function") return;
    const open = el.matches(":popover-open");
    if (items.length > 0 && !open) el.showPopover();
    if (items.length === 0 && open) el.hidePopover();
  }, [items.length]);

  return (
    <div ref={host} className="toaster" popover="manual" aria-live="polite">
      {items.map((i) => (
        <Toast key={i.id} item={i} />
      ))}
    </div>
  );
}
