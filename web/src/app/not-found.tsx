import Link from "next/link";
import { BrandSymbol } from "@/components/brand/BrandMark";
import { SiteFooter } from "@/components/shell/SiteFooter";
import { t } from "@/i18n";
import { withLocale } from "@/i18n/server";

function NotFound() {
  return (
    <div className="app-shell">
      <main className="page app-body">
        <div className="empty">
          <BrandSymbol size={64} />
          <h3>{t.notFound.title}</h3>
          <p>{t.notFound.text}</p>
          <Link href="/" className="btn">
            {t.notFound.back}
          </Link>
        </div>
      </main>
      <SiteFooter />
    </div>
  );
}

export default withLocale(NotFound);
