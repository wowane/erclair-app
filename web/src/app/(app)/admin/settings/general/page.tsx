import {
  InvitationDaysSetting,
  LanguageSetting,
  PublicUrlSetting,
  RequireTwoFactorSetting,
  TimezoneSetting,
} from "@/components/admin/InstanceSettings";
import { LockLegend } from "@/components/admin/SettingsParts";
import { SignupSettings } from "@/components/admin/SignupSettings";
import { t } from "@/i18n";
import { withLocale } from "@/i18n/server";
import { api } from "@/lib/api/server";
import type { InstanceSetting, SignupStatus } from "@/lib/api/types";

/** The instance's language, camera time zone, address and who can sign up: editable unless their environment variable
 *  is set (then locked). The admin creates and invites accounts from Photographers. */
async function SettingsGeneralPage() {
  const g = t.settings.general;
  const { settings, signup } = await api<{ settings: InstanceSetting[]; signup: SignupStatus }>("/admin/settings");
  const byKey = Object.fromEntries(settings.map((s) => [s.key, s])) as Record<InstanceSetting["key"], InstanceSetting>;
  const zones = Intl.supportedValuesOf("timeZone");

  return (
    <div className="stack">
      <section className="card" aria-labelledby="general-language">
        <div className="card-head">
          <div>
            <h2 id="general-language">{g.language.title}</h2>
            <p className="muted small">{g.language.hint}</p>
          </div>
        </div>
        <LanguageSetting setting={byKey.locale} />
      </section>

      <section className="card" aria-labelledby="general-timezone-title">
        <div className="card-head">
          <div>
            <h2 id="general-timezone-title">{g.timezone.title}</h2>
            <p className="muted small">{g.timezone.hint}</p>
          </div>
        </div>
        <TimezoneSetting setting={byKey.camera_timezone} zones={zones} />
      </section>

      <section className="card" aria-labelledby="general-public-url-title">
        <div className="card-head">
          <div>
            <h2 id="general-public-url-title">{t.settings.publicUrl.title}</h2>
            <p className="muted small">{t.settings.publicUrl.hint}</p>
          </div>
        </div>
        <PublicUrlSetting setting={byKey.public_url} />
      </section>

      <section className="card" aria-labelledby="general-invitations-title">
        <div className="card-head">
          <div>
            <h2 id="general-invitations-title">{t.settings.invitations.title}</h2>
            <p className="muted small">{t.settings.invitations.hint}</p>
          </div>
        </div>
        <InvitationDaysSetting setting={byKey.invitation_days} />
      </section>

      <section className="card" aria-labelledby="general-signup-title">
        <div className="card-head">
          <div>
            <h2 id="general-signup-title">{t.settings.signup.title}</h2>
            <p className="muted small">{t.settings.signup.hint}</p>
          </div>
        </div>
        <SignupSettings settings={byKey} status={signup} />
      </section>

      <section className="card" aria-labelledby="general-2fa-title">
        <div className="card-head">
          <div>
            <h2 id="general-2fa-title">{t.mfa.setting.title}</h2>
            <p className="muted small">{t.mfa.setting.hint}</p>
          </div>
        </div>
        <RequireTwoFactorSetting setting={byKey.require_2fa} />
      </section>

      <LockLegend settings={settings} />
    </div>
  );
}

export default withLocale(SettingsGeneralPage);
