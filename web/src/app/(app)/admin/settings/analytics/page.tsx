import { AnalyticsEditor } from "@/components/admin/AnalyticsEditor";
import { t } from "@/i18n";
import { withLocale } from "@/i18n/server";
import { api } from "@/lib/api/server";
import type { InstanceSetting } from "@/lib/api/types";

/** The tracking code (audience or ads) run on the pages of the web app. */
async function SettingsAnalyticsPage() {
  const a = t.settings.analytics;
  const { settings } = await api<{ settings: InstanceSetting[] }>("/admin/settings");
  return (
    <div className="stack">
      <section className="card" aria-labelledby="analytics-title">
        <div className="card-head">
          <div>
            <h2 id="analytics-title">{a.title}</h2>
            <p className="muted small">{a.hint}</p>
          </div>
        </div>
        <AnalyticsEditor initial={settings.find((s) => s.key === "analytics_script")?.value ?? ""} />
      </section>
    </div>
  );
}

export default withLocale(SettingsAnalyticsPage);
