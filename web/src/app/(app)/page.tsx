import { redirect } from "next/navigation";
import { withLocale } from "@/i18n/server";
import { getMe } from "@/lib/api/server";

async function Home() {
  const user = await getMe();
  redirect(user.role === "admin" ? "/admin/settings" : "/space");
}

export default withLocale(Home);
