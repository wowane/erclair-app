import type { Metadata } from "next";
import Link from "next/link";

import { AuthHeading } from "@/components/shell/AuthHeading";
import { AuthShell } from "@/components/shell/AuthShell";
import { t } from "@/i18n";
import { syncLocale, withLocale } from "@/i18n/server";
import { emailChangePreview } from "@/lib/api/server";
import { getBrand } from "@/lib/brand.server";

import { ConfirmForm } from "./ConfirmForm";

type Props = { params: Promise<{ token: string }> };

// A private link: kept out of search engines, and never sent along as a referrer to another site.
export async function generateMetadata(): Promise<Metadata> {
  await syncLocale();
  return { title: t.emailChange.title, robots: { index: false, follow: false }, referrer: "no-referrer" };
}

async function ConfirmEmailPage({ params }: Props) {
  const { token } = await params;
  const [change, brand] = await Promise.all([emailChangePreview(token), getBrand()]);
  return (
    <AuthShell>
      {change ? (
        <ConfirmForm token={token} email={change.email} app={brand.name} />
      ) : (
        <div className="stack" id="change-invalid">
          <AuthHeading title={t.emailChange.invalidTitle} lede={t.emailChange.invalidText} />
          <Link href="/account" className="btn">
            {t.emailChange.toAccount}
          </Link>
        </div>
      )}
    </AuthShell>
  );
}

export default withLocale(ConfirmEmailPage);
