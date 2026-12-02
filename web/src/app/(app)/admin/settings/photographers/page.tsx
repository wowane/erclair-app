import { PhotographersTabs } from "@/components/admin/PhotographersTabs";
import { t } from "@/i18n";
import { withLocale } from "@/i18n/server";
import { api } from "@/lib/api/server";
import type { AdminOverview, Invitation } from "@/lib/api/types";
import { bytes, num } from "@/lib/format";

import { UserList } from "../../UserList";

async function SettingsPhotographersPage() {
  const [data, inv] = await Promise.all([
    api<AdminOverview>("/admin/users"),
    api<{ invitations: Invitation[]; mail: { provider: string; ready: boolean } }>("/admin/invitations"),
  ]);
  const photographers = data.users.filter((u) => u.role === "photographer");
  const { totals } = data;

  return (
    <section className="stack" aria-labelledby="settings-photographers-title">
      <h2 id="settings-photographers-title" className="sr-only">
        {t.settings.sections.photographers}
      </h2>
      <div className="stats">
        <div className="stat">
          <span className="v">{totals.photographers}</span>
          <span className="l">{t.stats.photographers}</span>
        </div>
        <div className="stat">
          <span className="v">{totals.active}</span>
          <span className="l">{t.stats.active}</span>
        </div>
        <div className="stat">
          <span className="v">{num(totals.photos)}</span>
          <span className="l">{t.stats.received}</span>
        </div>
        <div className="stat">
          <span className="v">{bytes(totals.bytes)}</span>
          <span className="l">{t.stats.storage}</span>
        </div>
      </div>
      <PhotographersTabs
        list={<UserList users={photographers} />}
        count={photographers.length}
        invitations={inv.invitations}
        mailReady={inv.mail.ready}
      />
    </section>
  );
}

export default withLocale(SettingsPhotographersPage);
