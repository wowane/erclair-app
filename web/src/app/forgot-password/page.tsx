import type { Metadata } from "next";
import Link from "next/link";

import { AuthHeading } from "@/components/shell/AuthHeading";
import { AuthShell } from "@/components/shell/AuthShell";
import { t } from "@/i18n";
import { syncLocale, withLocale } from "@/i18n/server";
import { passwordResetAvailable } from "@/lib/api/server";

import { ForgotForm } from "./ForgotForm";

export async function generateMetadata(): Promise<Metadata> {
  await syncLocale();
  return { title: t.forgot.title, robots: { index: false, follow: false } };
}

async function ForgotPasswordPage() {
  const available = await passwordResetAvailable();
  return (
    <AuthShell>
      {available ? (
        <>
          <AuthHeading title={t.forgot.heading} lede={t.forgot.lede} />
          <ForgotForm />
        </>
      ) : (
        <div className="stack" id="forgot-unavailable">
          <AuthHeading title={t.forgot.unavailableTitle} lede={t.forgot.unavailableText} />
          <Link href="/login" className="btn">
            {t.forgot.back}
          </Link>
        </div>
      )}
    </AuthShell>
  );
}

export default withLocale(ForgotPasswordPage);
