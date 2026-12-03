import { BackButton } from "@/components/ui/BackButton";
import { EdgeSwipeBack } from "@/components/ui/EdgeSwipeBack";
import { t } from "@/i18n";
import { pageTitle, withLocale } from "@/i18n/server";

import { CreateUserForm } from "./CreateUserForm";

export const generateMetadata = pageTitle(() => t.newUser.title);

function NewUserPage() {
  return (
    <main className="page" style={{ maxWidth: 720 }}>
      <EdgeSwipeBack href="/admin/settings/photographers" />
      <div>
        <div className="row" style={{ gap: 12, flexWrap: "nowrap" }}>
          <BackButton href="/admin/settings/photographers" label={t.admin.title} />
          <h1>{t.newUser.title}</h1>
        </div>
        <p className="lede muted" style={{ marginTop: 6, fontSize: 15 }}>
          {t.newUser.lede}
        </p>
      </div>
      <CreateUserForm />
    </main>
  );
}

export default withLocale(NewUserPage);
