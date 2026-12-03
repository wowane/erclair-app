import { redirect } from "next/navigation";
import { withLocale } from "@/i18n/server";
import { getMe } from "@/lib/api/server";

async function AdminLayout({ children }: { children: React.ReactNode }) {
  const me = await getMe();
  if (me.role !== "admin") redirect("/space");
  return children;
}

export default withLocale(AdminLayout);
