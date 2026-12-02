"use client";

import { useRef } from "react";

/** The original laid over a zoomed photo, so it stays sharp. Fetched only once someone looks closer, shown
 *  once decoded (the web size meanwhile, and for good if it fails). `controls` carries `data-loading`. */
export function useFullImage(controls: React.RefObject<HTMLElement | null>) {
  const full = useRef<HTMLImageElement | null>(null);

  /** Over `img`, wherever the layout put it. */
  function place(img: HTMLImageElement) {
    const el = full.current;
    if (!el) return;
    el.style.left = `${img.offsetLeft}px`;
    el.style.top = `${img.offsetTop}px`;
    el.style.width = `${img.offsetWidth}px`;
    el.style.height = `${img.offsetHeight}px`;
  }

  function show(img: HTMLImageElement, src: string | undefined) {
    if (!src || full.current) return;
    const el = document.createElement("img");
    full.current = el;
    el.className = "viewer-full";
    el.alt = "";
    el.draggable = false;
    el.decoding = "async";
    el.src = src;
    controls.current?.setAttribute("data-loading", "");
    const done = () => full.current === el && controls.current?.removeAttribute("data-loading");
    el.decode().then(
      () => {
        if (full.current !== el) return; // browsed away meanwhile
        done();
        place(img);
        // The same transform, mid-animation included: both then move together.
        el.style.transition = img.style.transition;
        el.style.transform = img.style.transform;
        img.after(el);
      },
      done, // Nothing to tell: the web size stays.
    );
  }

  function drop() {
    full.current?.remove();
    full.current = null;
    controls.current?.removeAttribute("data-loading");
  }

  return { show, place, drop, element: () => full.current };
}
