"use client";

import { useMemo, useState } from "react";

type Paged<P> = { photos: P[]; next_cursor: string | null };

/** Gallery order: newest capture first, ties broken by id (same as the API's cursor). */
function byCapture(a: { id: string; sort_at: string }, b: { id: string; sort_at: string }): number {
  return Date.parse(b.sort_at) - Date.parse(a.sort_at) || (a.id < b.id ? 1 : a.id > b.id ? -1 : 0);
}

/** The first page comes from the server (and its live refreshes); older pages are fetched by
 *  cursor and kept. Merging by id means a refresh never drops or duplicates a photo. */
export function usePagedPhotos<P extends { id: string; sort_at: string }>(
  first: Paged<P>,
  load: (cursor: string) => Promise<Paged<P>>,
) {
  const [older, setOlder] = useState<P[]>([]);
  // undefined: nothing loaded yet, follow the server page; null: reached the end.
  const [cursor, setCursor] = useState<string | null | undefined>(undefined);
  const [loading, setLoading] = useState(false);
  // Deleted here: hidden at once, even from a server page fetched before the deletion.
  const [removed, setRemoved] = useState<ReadonlySet<string>>(new Set());
  const next = cursor === undefined ? first.next_cursor : cursor;

  const photos = useMemo(() => {
    const all = new Map(older.map((p) => [p.id, p]));
    for (const p of first.photos) all.set(p.id, p); // fresher copy (status, thumbnails)
    for (const id of removed) all.delete(id);
    return [...all.values()].sort(byCapture);
  }, [first.photos, older, removed]);

  function remove(ids: Iterable<string>) {
    setRemoved((prev) => new Set([...prev, ...ids]));
  }

  async function more() {
    if (!next || loading) return;
    setLoading(true);
    try {
      const page = await load(next);
      setOlder((prev) => [...prev, ...page.photos]);
      setCursor(page.next_cursor);
    } finally {
      setLoading(false);
    }
  }

  return { photos, hasMore: Boolean(next), loading, more, remove };
}
