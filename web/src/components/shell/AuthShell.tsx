import { AuthBrand } from "@/components/shell/AuthBrand";
import { SiteFooter } from "@/components/shell/SiteFooter";
import { getBrand } from "@/lib/brand.server";

/** The signed-out frame: the brand panel beside a centred card. */
export async function AuthShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="auth">
      <AuthBrand brand={await getBrand()} />
      <main className="auth-main">
        <div className="auth-card">{children}</div>
        <SiteFooter />
      </main>
    </div>
  );
}
