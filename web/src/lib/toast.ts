"use client";

import { useSyncExternalStore } from "react";

export type ToastKind = "error" | "success" | "info";
export type ToastItem = { id: number; kind: ToastKind; message: string; ms: number };

/** How long a toast stays: long enough to read it, errors a little longer. */
const DURATION: Record<ToastKind, number> = { error: 7000, success: 4000, info: 4000 };
/** More than this at once is noise: the oldest leaves first. */
const MAX_VISIBLE = 3;

let items: ToastItem[] = [];
let nextId = 1;
const listeners = new Set<() => void>();

function emit(next: ToastItem[]) {
  items = next;
  for (const l of listeners) l();
}

function push(kind: ToastKind, message: string): number {
  // The same message again (a double click, a retry) renews the toast instead of stacking a twin.
  const twin = items.find((i) => i.kind === kind && i.message === message);
  const id = nextId++;
  const toast = { id, kind, message, ms: DURATION[kind] };
  emit([...items.filter((i) => i !== twin), toast].slice(-MAX_VISIBLE));
  return id;
}

export function dismiss(id: number) {
  emit(items.filter((i) => i.id !== id));
}

/** Feedback for an action, floating above the page; callable from anywhere in the browser. */
export const toast = {
  error: (message: string) => push("error", message),
  success: (message: string) => push("success", message),
  info: (message: string) => push("info", message),
  dismiss,
};

const subscribe = (l: () => void) => {
  listeners.add(l);
  return () => void listeners.delete(l);
};
const EMPTY: ToastItem[] = [];

/** The current toasts (also the hook's snapshot; exported for tests). */
export const snapshot = () => items;

export const useToasts = () => useSyncExternalStore(subscribe, snapshot, () => EMPTY);
