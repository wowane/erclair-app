import { ImportFlow } from "@/components/imports/ImportFlow";
import { FtpCard } from "@/components/space/FtpCard";
import { BackButton } from "@/components/ui/BackButton";
import { EdgeSwipeBack } from "@/components/ui/EdgeSwipeBack";
import { Icon } from "@/components/ui/Icon";
import { PageTransition } from "@/components/ui/PageTransition";
import { t } from "@/i18n";
import { pageTitle, withLocale } from "@/i18n/server";
import { api, getMe } from "@/lib/api/server";
import type { AlbumList, Space } from "@/lib/api/types";
import { cameraBrands } from "@/lib/cameraBrands";

export const generateMetadata = pageTitle(() => t.guide.title);

/** Camera setup help: the generic steps, the photographer's FTP card and each brand's manuals. */
async function CameraSetupPage() {
  const me = await getMe();
  // Admins reach this page from a photographer's space: no FTP card of their own.
  const [space, albums] = me.ftp_username
    ? await Promise.all([api<Space>("/me/space"), api<AlbumList>("/me/albums")])
    : [null, null];

  return (
    <PageTransition>
      <main className="page">
        <EdgeSwipeBack href={space ? "/space" : "/admin/settings/photographers"} />
        <div>
          <div className="page-head">
            <div>
              <div className="row" style={{ gap: 12, flexWrap: "nowrap" }}>
                <BackButton
                  href={space ? "/space" : "/admin/settings/photographers"}
                  label={space ? t.space.title : t.nav.photographers}
                />
                <h1>{t.guide.title}</h1>
              </div>
              <p className="lede">{t.guide.subtitle}</p>
            </div>
          </div>
        </div>

        {/* Phone order: the route (is it sending, which quality, which album) first, then the FTP
          credentials, then the one-time setup steps. */}
        <div className="space-grid camera-grid">
          <div className="stack space-main">
            {space && albums && (
              <div className="space-flow keep">
                <ImportFlow space={space} importPath="/me/import" albums={albums} />
              </div>
            )}
            <section className="card" aria-labelledby="steps-title">
              <div className="card-head">
                <h2 id="steps-title">{t.guide.stepsTitle}</h2>
              </div>
              <ol className="steps" id="setup-steps">
                {t.guide.steps.map((step) => (
                  <li key={step.title}>
                    <div>
                      <strong>{step.title}</strong>
                      {step.path && (
                        <span className="path">
                          {step.path.map((it) => (
                            <span key={it}>{it}</span>
                          ))}
                        </span>
                      )}
                      {step.text && (
                        <p className="muted small" style={{ marginTop: step.path ? 4 : 0 }}>
                          {step.text}
                        </p>
                      )}
                    </div>
                  </li>
                ))}
              </ol>
            </section>

            <section className="card" aria-labelledby="brands-title">
              <div className="card-head">
                <div>
                  <h2 id="brands-title">{t.guide.brandsTitle}</h2>
                  <p className="muted small" style={{ marginTop: 4 }}>
                    {t.guide.brandsLede}
                  </p>
                </div>
              </div>
              <ul className="brand-list" id="brand-manuals">
                {cameraBrands.map((brand) => (
                  <li key={brand.id}>
                    <a className="brand-link" href={brand.url} target="_blank" rel="noopener noreferrer">
                      <strong>{brand.name}</strong>
                      <span className="muted small">{t.guide.brands[brand.id]}</span>
                      <Icon name="external" label={t.guide.opensInNewTab} />
                    </a>
                  </li>
                ))}
              </ul>
              <p className="muted small" style={{ marginTop: 14 }}>
                {t.guide.other}
              </p>
            </section>
          </div>

          {space && albums && (
            <aside className="stack space-side space-drawer on-dark keep">
              {/* The route above already says whether the camera is connected. */}
              <FtpCard space={space} rotatePath="/me/ftp-password" self help={false} status={false} />
            </aside>
          )}
        </div>
      </main>
    </PageTransition>
  );
}

export default withLocale(CameraSetupPage);
