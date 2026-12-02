import type { AuditEvent } from "@/lib/api/types";
import { dayKey } from "@/lib/format";

export type AuditFilters = { action: string; user: string; since: string; until: string };

export const NO_FILTERS: AuditFilters = { action: "", user: "", since: "", until: "" };

/** The query string of the audit endpoints for these filters (empty ones left out). `until` is a day, inclusive:
 *  the API takes the instant that ends it, so the next day's start is sent. */
export function auditQuery(filters: AuditFilters, extra: Record<string, string> = {}): string {
  const params = new URLSearchParams();
  if (filters.action) params.set("action", filters.action);
  if (filters.user.trim()) params.set("user", filters.user.trim());
  if (filters.since) params.set("since", filters.since);
  if (filters.until) params.set("until", nextDay(filters.until));
  for (const [key, value] of Object.entries(extra)) params.set(key, value);
  return params.toString();
}

function nextDay(day: string): string {
  const d = new Date(`${day}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + 1);
  return d.toISOString().slice(0, 10);
}

/** `detail` as a short readable line (`method: totp · failures: 2`), empty when there is none. */
export function detailLine(detail: Record<string, unknown> | null): string {
  if (!detail) return "";
  return Object.entries(detail)
    .map(([key, value]) => `${key}: ${Array.isArray(value) ? value.join(", ") : String(value)}`)
    .join(" · ");
}

/** Consecutive events of one local day together, in the order received. `at` is the first one's instant. */
export function byDay(events: AuditEvent[]): { key: string; at: string; events: AuditEvent[] }[] {
  const days: { key: string; at: string; events: AuditEvent[] }[] = [];
  for (const event of events) {
    const key = dayKey(event.at);
    const last = days.at(-1);
    if (last?.key === key) last.events.push(event);
    else days.push({ key, at: event.at, events: [event] });
  }
  return days;
}
