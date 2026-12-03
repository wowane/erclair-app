"use client";

import { useRouter } from "next/navigation";
import { addTransitionType, startTransition, useEffect, useRef } from "react";

import { GO_PREV } from "@/lib/transitions";

import { Icon } from "./Icon";

/** Edge of the screen where a swipe to the right starts, and how far it must go (px). */
const EDGE = 24;
const REACH = 88;

/** Swipe right from the left edge to go back, like a native screen. A chevron follows the finger and
 *  the move commits only on release past `REACH`. Touch only; a vertical start is a scroll and leaves it alone. */
export function EdgeSwipeBack({ href }: { href: string }) {
  const router = useRouter();
  const hint = useRef<HTMLDivElement>(null);

  useEffect(() => {
    router.prefetch(href);
    let start: { x: number; y: number; live: boolean } | null = null;
    const show = (dx: number) => {
      const el = hint.current;
      if (!el) return;
      const p = Math.min(dx / REACH, 1);
      el.style.opacity = String(p);
      el.style.transform = `translate3d(${Math.min(dx, REACH) * 0.5 - 20}px, 0, 0) scale(${0.7 + p * 0.3})`;
    };
    const down = (e: PointerEvent) => {
      if (e.pointerType !== "touch" || !e.isPrimary || e.clientX > EDGE || document.querySelector("dialog[open]"))
        return;
      start = { x: e.clientX, y: e.clientY, live: false };
    };
    const move = (e: PointerEvent) => {
      if (!start) return;
      const dx = e.clientX - start.x;
      const dy = e.clientY - start.y;
      if (!start.live) {
        if (Math.abs(dy) > 12 && Math.abs(dy) > Math.abs(dx)) {
          start = null;
          return;
        }
        if (dx > 10) start.live = true;
        else return;
      }
      show(dx);
    };
    const end = (e: PointerEvent) => {
      const s = start;
      start = null;
      show(0);
      if (!s?.live || e.type !== "pointerup" || e.clientX - s.x < REACH) return;
      startTransition(() => {
        addTransitionType(GO_PREV);
        router.push(href);
      });
    };
    window.addEventListener("pointerdown", down, { passive: true });
    window.addEventListener("pointermove", move, { passive: true });
    window.addEventListener("pointerup", end, { passive: true });
    window.addEventListener("pointercancel", end, { passive: true });
    return () => {
      window.removeEventListener("pointerdown", down);
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", end);
      window.removeEventListener("pointercancel", end);
    };
  }, [router, href]);

  return (
    <div ref={hint} className="edge-back" aria-hidden="true">
      <Icon name="chevronLeft" />
    </div>
  );
}
