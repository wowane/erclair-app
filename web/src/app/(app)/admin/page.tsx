import { redirect } from "next/navigation";
import { withLocale } from "@/i18n/server";

/** The photographers are a section of Administration. */
function AdminPage() {
  redirect("/admin/settings/photographers");
}

export default withLocale(AdminPage);
