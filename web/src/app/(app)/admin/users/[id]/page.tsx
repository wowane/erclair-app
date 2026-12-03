import Link from "next/link";
import { notFound } from "next/navigation";
import { Avatar } from "@/components/ui/Avatar";
import { BackButton } from "@/components/ui/BackButton";
import { EdgeSwipeBack } from "@/components/ui/EdgeSwipeBack";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { pageTitle, withLocale } from "@/i18n/server";
import { api } from "@/lib/api/server";
import type { UserProfile } from "@/lib/api/types";
import { ago, bytes, date, num, plural } from "@/lib/format";

import { OpenSpaceButton } from "./OpenSpaceButton";
import { UserActions } from "./UserActions";

export const generateMetadata = pageTitle(() => t.userPage.title);

const DAY = 86_400_000;

/** How fresh a moment is: green within a day, butter within a week, grey after (or never). */
function freshness(iso: string | null | undefined, now: number): "fresh" | "warm" | "cold" {
  if (!iso) return "cold";
  const age = now - new Date(iso).getTime();
  return age < DAY ? "fresh" : age < 7 * DAY ? "warm" : "cold";
}

function Presence({
  icon,
  label,
  at,
  now,
}: {
  icon: "user" | "wifi" | "image";
  label: string;
  at: string | null | undefined;
  now: number;
}) {
  return (
    <li className="pf-presence" data-fresh={freshness(at, now)}>
      <span className="pf-presence-icon">
        <Icon name={icon} />
      </span>
      <span className="pf-presence-text">
        <span className="small muted">{label}</span>
        <strong>{ago(at ?? null, now)}</strong>
      </span>
      <span className="pf-dot" aria-hidden="true" />
    </li>
  );
}

function Bar({ stored, duplicate, rejected }: { stored: number; duplicate: number; rejected: number }) {
  const total = Math.max(stored + duplicate + rejected, 1);
  return (
    <span className="pf-bar" aria-hidden="true">
      <i data-k="stored" style={{ flexGrow: stored / total }} />
      <i data-k="duplicate" style={{ flexGrow: duplicate / total }} />
      <i data-k="rejected" style={{ flexGrow: rejected / total }} />
    </span>
  );
}

/** What an admin needs to know about a photographer, without a single photo: who, how active, what is shared. */
async function UserPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const p = await api<UserProfile>(`/admin/users/${id}/profile`);
  if (p.user.role === "admin") notFound(); // admins have no photographer profile
  const { user, albums, photos } = p;
  const l = t.userPage.profile;
  const now = Date.now();
  const lastFtp = p.ftp?.last_login ?? null;

  return (
    <main className="page">
      <EdgeSwipeBack href="/admin/settings/photographers" />
      <div>
        <div className="page-head">
          <div className="row" style={{ gap: 14, flexWrap: "nowrap", minWidth: 0 }}>
            <BackButton href="/admin/settings/photographers" label={t.admin.title} />
            <Avatar user={user} large className={user.disabled ? "muted-av" : ""} />
            <div style={{ minWidth: 0 }}>
              <h1 style={{ overflowWrap: "anywhere" }}>{user.name}</h1>
              <p className="muted" style={{ marginTop: 4, overflowWrap: "anywhere" }}>
                {t.userPage.created(date(user.created_at))}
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

      <div className="pf-grid">
        <div className="stack">
          <section className="card" aria-labelledby="pf-id">
            <h2 id="pf-id" className="sr-only">
              {t.userPage.title}
            </h2>
            <dl className="pf-id">
              <div>
                <dt>{l.email}</dt>
                <dd>
                  {user.email ? (
                    <a href={`mailto:${user.email}`}>{user.email}</a>
                  ) : (
                    <span className="muted">{l.noEmail}</span>
                  )}
                </dd>
              </div>
              <div>
                <dt>{l.login}</dt>
                <dd className="mono">{user.login}</dd>
              </div>
              {user.ftp_username && user.ftp_username !== user.login && (
                <div>
                  <dt>{l.ftpUser}</dt>
                  <dd className="mono">{user.ftp_username}</dd>
                </div>
              )}
            </dl>
          </section>

          <section aria-label={l.activityTitle}>
            <ul className="pf-presences">
              <Presence icon="user" label={l.lastWeb} at={p.last_login_at} now={now} />
              <Presence icon="wifi" label={l.lastFtp} at={lastFtp} now={now} />
              <Presence icon="image" label={l.lastPhoto} at={photos.last_at} now={now} />
            </ul>
          </section>

          <div className="stats">
            <div className="stat">
              <span className="v">{num(photos.count)}</span>
              <span className="l">{l.photos}</span>
            </div>
            <div className="stat">
              <span className="v">{bytes(photos.bytes)}</span>
              <span className="l">{l.storage}</span>
            </div>
            <div className="stat">
              <span className="v">{num(albums.count)}</span>
              <span className="l">{l.albums}</span>
            </div>
            <div className="stat">
              <span className="v">{num(albums.shared.length)}</span>
              <span className="l">{l.shared}</span>
            </div>
          </div>

          {albums.shared.length > 0 && (
            <section className="card" aria-labelledby="pf-shared">
              <h2 id="pf-shared" style={{ marginBottom: 4 }}>
                {l.sharedTitle}
              </h2>
              <ul className="pf-list">
                {albums.shared.map((a) => (
                  <li key={a.id}>
                    <span className="pf-list-main">
                      <strong>{a.name}</strong>
                      <span className="small muted">{plural(a.count, t.plural.photo)}</span>
                    </span>
                    {a.protected && (
                      <span className="pill pill-soft" title={l.protectedLabel}>
                        <Icon name="lock" />
                        <span className="sr-only">{l.protectedLabel}</span>
                      </span>
                    )}
                    <a
                      className="btn btn-ghost btn-icon"
                      href={`/a/${a.slug}`}
                      target="_blank"
                      rel="noreferrer"
                      aria-label={`${l.openLink}: ${a.name}`}
                    >
                      <Icon name="external" />
                    </a>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>

        <div className="stack">
          <section className="card" aria-labelledby="pf-imports">
            <div className="card-head">
              <h2 id="pf-imports">{l.importsTitle}</h2>
              <Link href={`/admin/users/${user.id}/imports`} className="btn btn-ghost">
                {l.importsAll}
                <Icon name="chevronRight" />
              </Link>
            </div>
            {p.imports.length === 0 ? (
              <p className="muted">{l.importsNone}</p>
            ) : (
              <ul className="pf-list">
                {p.imports.map((i) => (
                  <li key={i.id} className="pf-import">
                    <span className="pf-list-main">
                      <strong>
                        {ago(i.started_at, now)}
                        {i.live && (
                          <span className="pill pill-live" style={{ marginLeft: 8 }}>
                            <span className="dot" />
                            {l.live}
                          </span>
                        )}
                      </strong>
                      <span className="small muted">
                        {num(i.counts.stored)} {l.stored}
                        {i.counts.duplicate > 0 && ` · ${num(i.counts.duplicate)} ${l.duplicate}`}
                        {i.counts.rejected > 0 && ` · ${num(i.counts.rejected)} ${l.rejected}`}
                        {` · ${bytes(i.received_bytes)}`}
                        {i.cameras.length > 0 && ` · ${i.cameras.join(", ")}`}
                      </span>
                      <Bar stored={i.counts.stored} duplicate={i.counts.duplicate} rejected={i.counts.rejected} />
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="card pf-privacy" aria-labelledby="pf-privacy">
            <div className="pf-privacy-icon">
              <Icon name="lock" />
            </div>
            <div className="txt">
              <h2 id="pf-privacy">{l.privacyTitle}</h2>
              <p className="muted small">{l.privacyText}</p>
            </div>
            <OpenSpaceButton id={user.id} name={user.name} />
          </section>
        </div>
      </div>

      <UserActions user={user} />
    </main>
  );
}

export default withLocale(UserPage);
