import type { Metadata, Viewport } from "next";
import { Outfit, Plus_Jakarta_Sans } from "next/font/google";

import { BrandProvider } from "@/components/brand/BrandProvider";
import { Analytics } from "@/components/shell/Analytics";
import { Toaster } from "@/components/ui/Toaster";
import { getLocale, localeScript, t } from "@/i18n";
import { publicInstance, syncLocale, withLocale } from "@/i18n/server";
import { getBrand } from "@/lib/brand.server";
import { chromeOf, paletteStyle } from "@/lib/themes";

import "./globals.css";

const outfit = Outfit({ subsets: ["latin"], weight: ["500", "700", "800"], variable: "--font-outfit" });
const jakarta = Plus_Jakarta_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-jakarta",
});

export async function generateMetadata(): Promise<Metadata> {
  await syncLocale();
  const brand = await getBrand();
  return {
    title: { default: brand.name, template: `%s · ${brand.name.replaceAll("%s", "")}` },
    description: brand.tagline || t.tagline,
    // The instance's icon, else the built-in ones (public/).
    icons: brand.icon
      ? { icon: brand.icon, apple: brand.icon }
      : { icon: ["/favicon.ico", { url: "/icon.svg", type: "image/svg+xml" }], apple: "/apple-icon.png" },
  };
}

// The UI language (WEB_LOCALE, or the one saved in the admin) and the instance's identity are read at run time:
// never prerender them.
export const dynamic = "force-dynamic";

export async function generateViewport(): Promise<Viewport> {
  const { theme, colors } = await getBrand();
  return { themeColor: chromeOf(theme, colors), width: "device-width", initialScale: 1 };
}

async function RootLayout({ children }: { children: React.ReactNode }) {
  const [instance, brand] = await Promise.all([publicInstance(), getBrand()]);
  return (
    <html
      lang={getLocale()}
      data-theme={brand.theme}
      style={paletteStyle(brand.theme, brand.colors)}
      className={`${outfit.variable} ${jakarta.variable}`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: localeScript() }} />
      </head>
      <body>
        <BrandProvider brand={brand}>
          {children}
          <Toaster />
        </BrandProvider>
        <Analytics snippet={instance?.analytics_script ?? ""} />
      </body>
    </html>
  );
}

export default withLocale(RootLayout);
