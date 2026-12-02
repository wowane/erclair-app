import { MailMessages } from "@/components/admin/emails/MailMessages";
import { MailSettings } from "@/components/admin/MailSettings";
import { LockLegend } from "@/components/admin/SettingsParts";
import { t } from "@/i18n";
import { withLocale } from "@/i18n/server";
import { api, getMe } from "@/lib/api/server";
import type { InstanceSetting, MailBanner } from "@/lib/api/types";

/** Everything about the instance's e-mails: how they are sent (your SMTP server or a REST API such as Resend) and
 *  what they look like (banner and HTML of each message). */
async function SettingsEmailPage() {
  const [{ settings }, me, banner] = await Promise.all([
    api<{ settings: InstanceSetting[] }>("/admin/settings"),
    getMe(),
    api<MailBanner>("/admin/mail/banner"),
  ]);
  const savedHtml = (key: string) => settings.find((s) => s.key === key)?.value ?? "";
  return (
    <div className="stack">
      <section className="card" aria-labelledby="email-title">
        <div className="card-head">
          <div>
            <h2 id="email-title">{t.settings.mail.title}</h2>
            <p className="muted small">{t.settings.mail.hint}</p>
          </div>
        </div>
        <MailSettings settings={settings} adminEmail={me.email} />
      </section>
      <LockLegend settings={settings} />
      <MailMessages
        initial={{ invitation: savedHtml("invitation_email_html"), reset: savedHtml("reset_email_html") }}
        banner={banner}
      />
    </div>
  );
}

export default withLocale(SettingsEmailPage);
