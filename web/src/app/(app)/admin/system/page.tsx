import { redirect } from "next/navigation";
import { withLocale } from "@/i18n/server";

/** The system view is a section of Administration. */
function SystemPage() {
  redirect("/admin/settings/state");
}

export default withLocale(SystemPage);
