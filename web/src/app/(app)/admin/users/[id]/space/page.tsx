import { notFound } from "next/navigation";
import { SpaceView } from "@/components/space/SpaceView";
import { Avatar } from "@/components/ui/Avatar";
import { BackButton } from "@/components/ui/BackButton";
import { EdgeSwipeBack } from "@/components/ui/EdgeSwipeBack";
import { t } from "@/i18n";
import { pageTitle, withLocale } from "@/i18n/server";
import { api } from "@/lib/api/server";
import type { Space } from "@/lib/api/types";
import { date } from "@/lib/format";

export const generateMetadata = pageTitle(() => t.userPage.title);

async function UserSpacePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const space = await api<Space>(`/admin/users/${id}`);
  if (!space.ftp) notFound(); // admins have no FTP space
  const { user } = space;

  return (
    <main className="page">
      <EdgeSwipeBack href={`/admin/users/${user.id}`} />
      <div>
        <div className="page-head">
          <div className="row" style={{ gap: 14, flexWrap: "nowrap", minWidth: 0 }}>
            <BackButton href={`/admin/users/${user.id}`} label={user.name} />
            <Avatar user={user} large className={user.disabled ? "muted-av" : ""} />
            <div style={{ minWidth: 0 }}>
              <h1 style={{ overflowWrap: "anywhere" }}>{user.name}</h1>
              <p className="muted" style={{ marginTop: 4, overflowWrap: "anywhere" }}>
                {user.login} · {t.userPage.created(date(user.created_at))}
              </p>
            </div>
          </div>
          {user.disabled && (
            <span className="pill pill-danger">
              <span className="dot" />
              {t.userPage.suspended}
            </span>
          )}
        </div>
      </div>

      <SpaceView
        space={space}
        rotatePath={`/admin/users/${user.id}/ftp-password`}
        importPath={`/admin/users/${user.id}/import`}
        journalHref={`/admin/users/${user.id}/imports`}
        asAdmin
      />
    </main>
  );
}

export default withLocale(UserSpacePage);
