import type { Metadata } from "next";
import Link from "next/link";
import { AcceptForm } from "@/components/shell/AcceptForm";
import { AuthBrand } from "@/components/shell/AuthBrand";
import { SiteFooter } from "@/components/shell/SiteFooter";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { syncLocale, withLocale } from "@/i18n/server";
import { invitationPreview } from "@/lib/api/server";
import { getBrand } from "@/lib/brand.server";

type Props = { params: Promise<{ token: string }> };

// A private link: kept out of search engines, and never sent along as a referrer to another site.
export async function generateMetadata(): Promise<Metadata> {
  await syncLocale();
  return { title: t.join.title, robots: { index: false, follow: false }, referrer: "no-referrer" };
}

async function InvitePage({ params }: Props) {
  const { token } = await params;
  const [invitation, brand] = await Promise.all([invitationPreview(token), getBrand()]);

  return (
    <div className="auth">
      <AuthBrand brand={brand} />
      <main className="auth-main">
        <div className="auth-card">
          {invitation ? (
            <>
              <div>
                <h1>{t.join.heading(brand.name)}</h1>
                <p className="muted" style={{ marginTop: 6, fontSize: 15 }}>
                  {t.join.lede(invitation.email)}
                </p>
              </div>
              <AcceptForm
                path={`/public/invitations/${encodeURIComponent(token)}`}
                email={invitation.email}
                name={invitation.name ?? ""}
              />
            </>
          ) : (
            <div className="stack" id="invite-invalid">
              <div>
                <h1>{t.join.invalidTitle}</h1>
                <p className="muted" style={{ marginTop: 6, fontSize: 15 }}>
                  {t.join.invalidText}
                </p>
              </div>
              <Link href="/login" className="btn">
                <Icon name="user" />
                {t.join.toLogin}
              </Link>
            </div>
          )}
        </div>
        <SiteFooter />
      </main>
    </div>
  );
}

export default withLocale(InvitePage);
