import { AppShell } from "@/components/shell/AppShell";
import { withLocale } from "@/i18n/server";
import { getMe } from "@/lib/api/server";

async function AppLayout({ children }: { children: React.ReactNode }) {
  const user = await getMe();
  return <AppShell user={user}>{children}</AppShell>;
}

export default withLocale(AppLayout);
