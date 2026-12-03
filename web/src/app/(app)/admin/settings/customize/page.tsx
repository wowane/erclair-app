import { BrandingEditor } from "@/components/admin/branding/BrandingEditor";
import { withLocale } from "@/i18n/server";
import { api } from "@/lib/api/server";
import type { InstanceSetting } from "@/lib/api/types";
import { getBrand } from "@/lib/brand.server";

/** The instance's own identity (white label): name, tagline, pictures, colour theme and footer. */
async function SettingsCustomizePage() {
  const [{ settings }, brand] = await Promise.all([
    api<{ settings: InstanceSetting[] }>("/admin/settings"),
    getBrand(),
  ]);
  return <BrandingEditor settings={settings} brand={brand} />;
}

export default withLocale(SettingsCustomizePage);
