import Link from "next/link";

import { AuthBrand } from "@/components/shell/AuthBrand";
import { SiteFooter } from "@/components/shell/SiteFooter";
import { t } from "@/i18n";
import { pageTitle, publicInstance, withLocale } from "@/i18n/server";
import { passwordResetAvailable } from "@/lib/api/server";
import { getBrand } from "@/lib/brand.server";

import { LoginForm } from "./LoginForm";

export const generateMetadata = pageTitle(() => t.login.title);

async function LoginPage() {
  const [canReset, brand, instance] = await Promise.all([passwordResetAvailable(), getBrand(), publicInstance()]);
  return (
    <div className="auth">
      <AuthBrand brand={brand} />
      <main className="auth-main">
        <div className="auth-card">
          <div>
            <h1>{t.login.heading}</h1>
            <p className="muted" style={{ marginTop: 6, fontSize: 15 }}>
              {t.login.lede}
            </p>
          </div>
          <LoginForm canReset={canReset} />
          {instance?.signup ? (
            <p className="small muted">
              {t.login.noAccountYet}{" "}
              <Link href="/signup" id="signup-link">
                {t.login.signUp}
              </Link>
            </p>
          ) : (
            <p className="small muted">{t.login.noAccount(brand.name)}</p>
          )}
        </div>
        <SiteFooter />
      </main>
    </div>
  );
}

export default withLocale(LoginPage);
