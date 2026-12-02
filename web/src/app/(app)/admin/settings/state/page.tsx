import { SystemServices } from "@/components/admin/SystemServices";
import { AutoRefresh } from "@/components/ui/AutoRefresh";
import { t } from "@/i18n";
import { withLocale } from "@/i18n/server";
import { loadServicePanels } from "@/lib/panels";

async function SettingsStatePage() {
  const panels = await loadServicePanels();
  return (
    <section className="stack" aria-labelledby="settings-state-title">
      <AutoRefresh seconds={15} />
      <div>
        <h2 id="settings-state-title" className="sr-only">
          {t.settings.sections.state}
        </h2>
        <p className="muted">{t.system.lede}</p>
      </div>
      <SystemServices panels={panels} />
    </section>
  );
}

export default withLocale(SettingsStatePage);
