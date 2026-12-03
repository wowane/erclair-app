"use client";

import { ViewTransition } from "react";

import { GO_NEXT, GO_PREV } from "@/lib/transitions";

/** Wrap each page's content in this (in `page.tsx` / `loading.tsx`, not in a layout: a layout persists,
 *  so its enter and exit would never run). The bars around it stay still. */
export function PageTransition({ children }: { children: React.ReactNode }) {
  return (
    <ViewTransition
      enter={{ [GO_NEXT]: `page-in ${GO_NEXT}`, [GO_PREV]: `page-in ${GO_PREV}`, default: "none" }}
      exit={{ [GO_NEXT]: `page-out ${GO_NEXT}`, [GO_PREV]: `page-out ${GO_PREV}`, default: "none" }}
      default="none"
    >
      {children}
    </ViewTransition>
  );
}
