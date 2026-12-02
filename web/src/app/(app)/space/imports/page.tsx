import { ImportLog } from "@/components/imports/ImportLog";
import { AutoRefresh } from "@/components/ui/AutoRefresh";
import { PageTransition } from "@/components/ui/PageTransition";
import { t } from "@/i18n";
import { pageTitle, withLocale } from "@/i18n/server";
import { api } from "@/lib/api/server";
import type { ImportLog as Log } from "@/lib/api/types";

export const generateMetadata = pageTitle(() => t.journal.title);

async function ImportsPage({ searchParams }: { searchParams: Promise<{ open?: string }> }) {
  const [{ open }, log] = await Promise.all([searchParams, api<Log>("/me/imports")]);
  return (
    <PageTransition>
      <main className="page">
        <AutoRefresh />
        <div>
          <div className="page-head">
            <div>
              <h1>{t.journal.title}</h1>
              <p className="lede">{t.journal.lede}</p>
            </div>
          </div>
        </div>
        <ImportLog first={log} apiPath="/me/imports" initialOpen={open} />
      </main>
    </PageTransition>
  );
}

export default withLocale(ImportsPage);
