import { AuthBrand } from "@/components/shell/AuthBrand";
import { SiteFooter } from "@/components/shell/SiteFooter";
import { t } from "@/i18n";
import { pageTitle, withLocale } from "@/i18n/server";
import { passwordResetAvailable } from "@/lib/api/server";
import { getBrand } from "@/lib/brand.server";

import { LoginForm } from "./LoginForm";

export const generateMetadata = pageTitle(() => t.login.title);

async function LoginPage() {
  const [canReset, brand] = await Promise.all([passwordResetAvailable(), getBrand()]);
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
          <p className="small muted">{t.login.noAccount(brand.name)}</p>
        </div>
        <SiteFooter />
      </main>
    </div>
  );
}

export default withLocale(LoginPage);
