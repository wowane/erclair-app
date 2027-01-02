import type { Metadata } from "next";
import Link from "next/link";

import { AcceptForm } from "@/components/shell/AcceptForm";
import { AuthHeading } from "@/components/shell/AuthHeading";
import { AuthShell } from "@/components/shell/AuthShell";
import { t } from "@/i18n";
import { syncLocale, withLocale } from "@/i18n/server";
import { signupPreview } from "@/lib/api/server";
import { getBrand } from "@/lib/brand.server";

type Props = { params: Promise<{ token: string }> };

// A private link: kept out of search engines, and never sent along as a referrer to another site.
export async function generateMetadata(): Promise<Metadata> {
  await syncLocale();
  return { title: t.join.title, robots: { index: false, follow: false }, referrer: "no-referrer" };
}

async function ConfirmedSignupPage({ params }: Props) {
  const { token } = await params;
  const [signup, brand] = await Promise.all([signupPreview(token), getBrand()]);
  return (
    <AuthShell>
      {signup ? (
        <>
          <AuthHeading title={t.join.heading(brand.name)} lede={t.join.lede(signup.email)} />
          <AcceptForm path={`/public/signup/${encodeURIComponent(token)}`} email={signup.email} />
        </>
      ) : (
        <div className="stack" id="signup-invalid">
          <AuthHeading title={t.join.invalidTitle} lede={t.signup.invalidText} />
          <Link href="/signup" className="btn">
            {t.signup.askAgain}
          </Link>
        </div>
      )}
    </AuthShell>
  );
}

export default withLocale(ConfirmedSignupPage);
