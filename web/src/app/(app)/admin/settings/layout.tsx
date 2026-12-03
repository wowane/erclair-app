import { t } from "@/i18n";
import { pageTitle, withLocale } from "@/i18n/server";

import { SettingsNav } from "./SettingsNav";

export const generateMetadata = pageTitle(() => t.settings.title);

function SettingsLayout({ children }: { children: React.ReactNode }) {
  return (
    <main className="page" id="settings">
      <div className="page-head">
        <div>
          <h1>{t.settings.title}</h1>
          <p className="lede">{t.settings.lede}</p>
        </div>
      </div>
      <div className="settings-shell">
        <SettingsNav />
        <div className="settings-body">{children}</div>
      </div>
    </main>
  );
}

export default withLocale(SettingsLayout);
