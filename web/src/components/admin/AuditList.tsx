import { t } from "@/i18n";
import type { AuditEvent } from "@/lib/api/types";
import { byDay, detailLine } from "@/lib/audit";
import { clock, date, dayLabel } from "@/lib/format";

const COLUMNS = ["time", "action", "actor", "target", "detail", "ip"] as const;

/** The events as a table of thin rows grouped by day. A success is only a dot; a failure or a refusal is also
 *  spelled out. The target is left empty when it is the author. On narrow widths each row folds (see the CSS). */
export function AuditList({ events }: { events: AuditEvent[] }) {
  const a = t.audit;
  const label = (code: string) => (a.actions as Record<string, string>)[code] ?? code; // codes the UI has no copy for yet

  return (
    <div className="audit-box">
      <table className="audit-table" id="audit-list">
        <thead>
          <tr className="audit-row audit-head">
            {COLUMNS.map((c) => (
              <th key={c} scope="col" className={`audit-${c}`}>
                {a.columns[c]}
              </th>
            ))}
          </tr>
        </thead>
        {byDay(events).map((day) => (
          <tbody key={day.key}>
            <tr className="audit-day">
              <th colSpan={COLUMNS.length} scope="colgroup" suppressHydrationWarning>
                {dayLabel(day.at)}
              </th>
            </tr>
            {day.events.map((e) => (
              <tr key={e.id} className="audit-row audit-item" data-outcome={e.outcome}>
                <td className="audit-time">
                  <time dateTime={e.at} title={date(e.at)} suppressHydrationWarning>
                    {clock(e.at, true)}
                  </time>
                </td>
                <td className="audit-action">
                  <span className="audit-dot" title={a.outcomes[e.outcome]} aria-hidden="true" />
                  <strong>{label(e.action)}</strong>
                  <span className={e.outcome === "success" ? "sr-only" : "audit-outcome"}>{a.outcomes[e.outcome]}</span>
                </td>
                <td className="audit-actor">{e.actor_login ?? "—"}</td>
                <td className="audit-target">{e.target_login !== e.actor_login ? e.target_login : null}</td>
                <td className="audit-detail">{detailLine(e.detail)}</td>
                <td className="audit-ip">{e.ip}</td>
              </tr>
            ))}
          </tbody>
        ))}
      </table>
    </div>
  );
}
