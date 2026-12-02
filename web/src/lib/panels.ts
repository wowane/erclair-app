import "server-only";

import type { ServicePanel } from "@/components/admin/SystemServices";
import { t } from "@/i18n";
import { api } from "@/lib/api/server";
import type { SystemOverview } from "@/lib/api/types";
import { ago } from "@/lib/format";
import { webInfo } from "@/lib/system";

/** One panel per service for the system view: web, API and each worker (or a placeholder when none reported). */
export async function loadServicePanels(): Promise<ServicePanel[]> {
  const { api: apiInfo, workers } = await api<SystemOverview>("/admin/system");
  const s = t.system;

  // Web and API answer by definition: this page went through both.
  return [
    { key: "web", title: s.services.web, hint: s.serviceHint.web, info: webInfo(), online: true },
    {
      key: "api",
      title: s.services.api,
      hint: s.serviceHint.api,
      info: apiInfo,
      online: true,
      status: apiInfo.started_at ? s.startedAt(ago(apiInfo.started_at)) : undefined,
    },
    ...(workers.length === 0
      ? [{ key: "worker-none", title: s.services.worker, hint: s.serviceHint.worker, info: null, online: false }]
      : workers.map((w) => ({
          key: `worker-${w.id}`,
          title: workers.length > 1 ? `${s.services.worker} · ${w.id}` : s.services.worker,
          hint: s.serviceHint.worker,
          info: w,
          online: w.online,
          status: `${w.id} · ${s.startedAt(ago(w.started_at))} · ${s.seenAt(ago(w.last_seen_at))}`,
        }))),
  ];
}
