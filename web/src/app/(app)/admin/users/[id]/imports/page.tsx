import { ImportLog } from "@/components/imports/ImportLog";
import { AutoRefresh } from "@/components/ui/AutoRefresh";
import { BackButton } from "@/components/ui/BackButton";
import { EdgeSwipeBack } from "@/components/ui/EdgeSwipeBack";
import { t } from "@/i18n";
import { pageTitle, withLocale } from "@/i18n/server";
import { api } from "@/lib/api/server";
import type { ImportLog as Log, Space } from "@/lib/api/types";

export const generateMetadata = pageTitle(() => t.journal.title);

/** A photographer's import log, as the admin sees it (support: "my photos did not arrive"). */
async function UserImportsPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ open?: string }>;
}) {
  const [{ id }, { open }] = await Promise.all([params, searchParams]);
  const [space, log] = await Promise.all([api<Space>(`/admin/users/${id}`), api<Log>(`/admin/users/${id}/imports`)]);
  return (
    <main className="page">
      <AutoRefresh />
      <EdgeSwipeBack href={`/admin/users/${id}`} />
      <div>
        <div className="page-head">
          <div>
            <div className="row" style={{ gap: 12, flexWrap: "nowrap" }}>
              <BackButton href={`/admin/users/${id}`} label={space.user.name} />
              <h1>{t.journal.title}</h1>
            </div>
            <p className="lede">{t.journal.lede}</p>
          </div>
        </div>
      </div>
      <ImportLog first={log} apiPath={`/admin/users/${id}/imports`} initialOpen={open} />
    </main>
  );
}

export default withLocale(UserImportsPage);
