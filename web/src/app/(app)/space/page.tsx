import { redirect } from "next/navigation";
import { SpaceView } from "@/components/space/SpaceView";
import { PageTransition } from "@/components/ui/PageTransition";
import { t } from "@/i18n";
import { pageTitle, withLocale } from "@/i18n/server";
import { api, getMe } from "@/lib/api/server";
import type { AlbumList, Space } from "@/lib/api/types";

export const generateMetadata = pageTitle(() => t.space.title);

async function SpacePage() {
  const me = await getMe();
  if (!me.ftp_username) redirect("/admin/settings");
  const [space, albums] = await Promise.all([api<Space>("/me/space"), api<AlbumList>("/me/albums")]);

  return (
    <PageTransition>
      <main className="page page-space">
        <div className="page-head">
          <div>
            <h1>{t.space.hello(me.name.split(" ")[0]!)}</h1>
            <p className="lede">{t.space.lede}</p>
          </div>
        </div>
        <SpaceView
          space={space}
          albums={albums}
          rotatePath="/me/ftp-password"
          importPath="/me/import"
          journalHref="/space/imports"
        />
      </main>
    </PageTransition>
  );
}

export default withLocale(SpacePage);
