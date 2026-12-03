import type { Metadata } from "next";
import Link from "next/link";

import { AuthHeading } from "@/components/shell/AuthHeading";
import { AuthShell } from "@/components/shell/AuthShell";
import { t } from "@/i18n";
import { syncLocale, withLocale } from "@/i18n/server";
import { passwordResetValid } from "@/lib/api/server";

import { ResetForm } from "./ResetForm";

type Props = { params: Promise<{ token: string }> };

// A private link: kept out of search engines, and never sent along as a referrer to another site.
export async function generateMetadata(): Promise<Metadata> {
  await syncLocale();
  return { title: t.reset.title, robots: { index: false, follow: false }, referrer: "no-referrer" };
}

async function ResetPasswordPage({ params }: Props) {
  const { token } = await params;
  const valid = await passwordResetValid(token);
  return (
    <AuthShell>
      {valid ? (
        <>
          <AuthHeading title={t.reset.heading} lede={t.reset.lede} />
          <ResetForm token={token} />
        </>
      ) : (
        <div className="stack" id="reset-invalid">
          <AuthHeading title={t.reset.invalidTitle} lede={t.reset.invalidText} />
          <Link href="/forgot-password" className="btn">
            {t.reset.askAgain}
          </Link>
        </div>
      )}
    </AuthShell>
  );
}

export default withLocale(ResetPasswordPage);
