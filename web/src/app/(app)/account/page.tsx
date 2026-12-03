import { t } from "@/i18n";
import { pageTitle, withLocale } from "@/i18n/server";
import { api, getMe } from "@/lib/api/server";
import type { MfaStatus } from "@/lib/api/types";
import { SecurityCard } from "./_security/SecurityCard";
import { AvatarEditor } from "./AvatarEditor";
import { EmailForm } from "./EmailForm";
import { PasswordForm } from "./PasswordForm";
import { ProfileForm } from "./ProfileForm";

export const generateMetadata = pageTitle(() => t.account.title);

async function AccountPage() {
  const me = await getMe();
  const mfa = await api<MfaStatus>("/me/mfa");
  return (
    <main className="page" style={{ maxWidth: 720 }}>
      <div className="page-head">
        <div>
          <h1>{t.account.title}</h1>
          <p className="lede">{t.account.lede}</p>
        </div>
      </div>
      <section className="card stack">
        <div>
          <h2 style={{ overflowWrap: "anywhere" }}>{me.name}</h2>
          <p className="muted" style={{ overflowWrap: "anywhere" }}>
            {me.login} · {t.roles[me.role]}
          </p>
        </div>
        <AvatarEditor user={me} />
      </section>
      {/* Required and not set up yet: this is the only thing the account can do, so it comes first. */}
      {mfa.setup_required && <SecurityCard initial={mfa} />}
      {me.role === "admin" ? (
        <section className="card stack">
          <h2>{t.account.managedTitle}</h2>
          <p className="muted">{t.account.managedText}</p>
        </section>
      ) : (
        <>
          <ProfileForm user={me} />
          <EmailForm email={me.email} />
          <PasswordForm />
        </>
      )}
      {!mfa.setup_required && <SecurityCard initial={mfa} />}
    </main>
  );
}

export default withLocale(AccountPage);
