import { redirect } from "next/navigation";
import { AlbumCard } from "@/components/albums/AlbumCard";
import { NewAlbumButton } from "@/components/albums/AlbumForms";
import { AutoRefresh } from "@/components/ui/AutoRefresh";
import { PageTransition } from "@/components/ui/PageTransition";
import { t } from "@/i18n";
import { pageTitle, withLocale } from "@/i18n/server";
import { api, getMe } from "@/lib/api/server";
import type { AlbumList } from "@/lib/api/types";

export const generateMetadata = pageTitle(() => t.albums.title);

async function AlbumsPage() {
  const me = await getMe();
  if (!me.ftp_username) redirect("/admin/settings");
  const data = await api<AlbumList>("/me/albums");
  const live = data.albums.find((a) => a.live);

  return (
    <PageTransition>
      <main className="page">
        <AutoRefresh />
        <div className="page-head">
          <div>
            <h1>{t.albums.title}</h1>
            <p className="lede">{t.albums.lede}</p>
          </div>
          <NewAlbumButton hasLive={Boolean(live)} />
        </div>

        <ul className="albums">
          {live && <AlbumCard album={live} />}
          <AlbumCard album={{ ...data.roll, live: !live }} />
          {data.albums
            .filter((a) => !a.live)
            .map((a) => (
              <AlbumCard key={a.id} album={a} />
            ))}
        </ul>
        {data.albums.length === 0 && <p className="muted">{t.albums.empty}</p>}
      </main>
    </PageTransition>
  );
}

export default withLocale(AlbumsPage);
