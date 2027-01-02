import Link from "next/link";

import { AuthHeading } from "@/components/shell/AuthHeading";
import { AuthShell } from "@/components/shell/AuthShell";
import { t } from "@/i18n";
import { pageTitle, publicInstance, withLocale } from "@/i18n/server";
import { getBrand } from "@/lib/brand.server";

import { SignupForm } from "./SignupForm";

export const generateMetadata = pageTitle(() => t.signup.title);

async function SignupPage() {
  const [instance, brand] = await Promise.all([publicInstance(), getBrand()]);
  return (
    <AuthShell>
      {instance?.signup ? (
        <>
          <AuthHeading title={t.signup.heading} lede={t.signup.lede(brand.name)} />
          <SignupForm />
        </>
      ) : (
        <div className="stack" id="signup-closed">
          <AuthHeading title={t.signup.closedTitle} lede={t.signup.closedText(brand.name)} />
          <Link href="/login" className="btn">
            {t.signup.back}
          </Link>
        </div>
      )}
    </AuthShell>
  );
}

export default withLocale(SignupPage);
