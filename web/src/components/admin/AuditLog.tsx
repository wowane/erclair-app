"use client";

import { useState } from "react";
import { AuditList } from "@/components/admin/AuditList";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { call, messageOf } from "@/lib/api/client";
import type { AuditEvent, AuditPage } from "@/lib/api/types";
import { type AuditFilters, auditQuery, NO_FILTERS } from "@/lib/audit";

/** The audit trail: filters, the events newest first, and a download of what the filters select. */
export function AuditLog({ first }: { first: AuditPage }) {
  const a = t.audit;
  const label = (code: string) => (a.actions as Record<string, string>)[code] ?? code; // codes the UI has no copy for yet
  const [draft, setDraft] = useState<AuditFilters>(NO_FILTERS);
  const [applied, setApplied] = useState<AuditFilters>(NO_FILTERS);
  const [events, setEvents] = useState<AuditEvent[]>(first.events);
  const [cursor, setCursor] = useState(first.next_cursor);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load(filters: AuditFilters, after: string | null) {
    setBusy(true);
    setError(null);
    try {
      const page = await call<AuditPage>(
        "GET",
        `/admin/audit?${auditQuery(filters, { limit: "50", ...(after ? { cursor: after } : {}) })}`,
      );
      setEvents((old) => (after ? [...old, ...page.events] : page.events));
      setCursor(page.next_cursor);
    } catch (err) {
      setError(messageOf(err, a.loadError));
    } finally {
      setBusy(false);
    }
  }

  function apply(e: React.FormEvent) {
    e.preventDefault();
    setApplied(draft);
    void load(draft, null);
  }

  const set = (key: keyof AuditFilters) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setDraft((d) => ({ ...d, [key]: e.target.value }));

  return (
    <div className="stack">
      <form className="audit-filters" onSubmit={apply} aria-label={a.filters}>
        <label>
          <span className="small muted">{a.action}</span>
          <select id="audit-action" className="input" value={draft.action} onChange={set("action")}>
            <option value="">{a.anyAction}</option>
            {first.actions.map((code) => (
              <option key={code} value={code}>
                {label(code)}
              </option>
            ))}
          </select>
        </label>
        <label>
          <span className="small muted">{a.person}</span>
          <input
            id="audit-user"
            className="input"
            value={draft.user}
            onChange={set("user")}
            placeholder={a.personHint}
            maxLength={64}
          />
        </label>
        <label>
          <span className="small muted">{a.since}</span>
          <input id="audit-since" className="input" type="date" value={draft.since} onChange={set("since")} />
        </label>
        <label>
          <span className="small muted">{a.until}</span>
          <input id="audit-until" className="input" type="date" value={draft.until} onChange={set("until")} />
        </label>
        <button type="submit" id="audit-apply" className="btn" disabled={busy}>
          {a.apply}
        </button>
      </form>

      <div className="audit-download">
        <span className="small muted">{a.download}</span>
        {(["csv", "jsonl"] as const).map((format) => (
          <a
            key={format}
            id={`audit-download-${format}`}
            className="btn btn-ghost"
            href={`/api/admin/audit/export?${auditQuery(applied, { format })}`}
            download
          >
            <Icon name="download" />
            {format === "csv" ? a.csv : a.jsonl}
          </a>
        ))}
      </div>

      {error && (
        <p className="alert" role="alert">
          {error}
        </p>
      )}

      {events.length === 0 ? (
        <div className="card empty">
          <p>{a.empty}</p>
        </div>
      ) : (
        <AuditList events={events} />
      )}

      {cursor && (
        <button
          type="button"
          className="btn btn-ghost"
          id="audit-more"
          disabled={busy}
          onClick={() => load(applied, cursor)}
        >
          {busy ? a.loading : a.more}
        </button>
      )}
    </div>
  );
}
