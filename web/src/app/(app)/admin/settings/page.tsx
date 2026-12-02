import { redirect } from "next/navigation";
import { withLocale } from "@/i18n/server";

function SettingsIndex() {
  redirect("/admin/settings/state");
}

export default withLocale(SettingsIndex);
