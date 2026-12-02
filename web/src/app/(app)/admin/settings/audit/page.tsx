import { AuditLog } from "@/components/admin/AuditLog";
import { t } from "@/i18n";
import { withLocale } from "@/i18n/server";
import { api } from "@/lib/api/server";
import type { AuditPage } from "@/lib/api/types";

async function SettingsAuditPage() {
  const first = await api<AuditPage>("/admin/audit?limit=50");
  return (
    <section className="stack" aria-labelledby="settings-audit-title">
      <div>
        <h2 id="settings-audit-title" className="sr-only">
          {t.settings.sections.audit}
        </h2>
        <p className="muted">{t.audit.lede}</p>
      </div>
      <AuditLog first={first} />
    </section>
  );
}

export default withLocale(SettingsAuditPage);
