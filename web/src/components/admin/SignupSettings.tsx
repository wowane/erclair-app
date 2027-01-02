import Link from "next/link";

import { NumberSetting, YesNoSetting } from "@/components/admin/SettingControls";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import type { InstanceSetting, SignupStatus } from "@/lib/api/types";

type Key = "signup_enabled" | "signup_daily_emails" | "signup_max_accounts" | "mail_daily_limit";

/** Open sign-up: the switch, what bounds its cost, and whether it is really open with them. */
export function SignupSettings({ settings, status }: { settings: Record<Key, InstanceSetting>; status: SignupStatus }) {
  const g = t.settings.signup;
  const { signup_enabled, signup_daily_emails, signup_max_accounts, mail_daily_limit } = settings;
  return (
    <div className="stack">
      <YesNoSetting
        setting={signup_enabled}
        id="general-signup"
        label={g.label}
        free={g.free}
        on={g.on}
        off={g.off}
        refresh
      />
      <State settings={settings} status={status} />
      <NumberSetting
        setting={signup_daily_emails}
        id="general-signup-daily-emails"
        {...g.dailyEmails}
        min={1}
        max={100_000}
        range={g.range(1, 100_000)}
        refresh
      />
      <NumberSetting
        setting={signup_max_accounts}
        id="general-signup-max-accounts"
        {...g.maxAccounts}
        min={1}
        max={100_000}
        range={g.range(1, 100_000)}
        refresh
      />
      <NumberSetting
        setting={mail_daily_limit}
        id="general-mail-daily-limit"
        {...g.dailyLimit}
        min={0}
        max={100_000}
        range={g.range(0, 100_000)}
        refresh
      />
    </div>
  );
}

function State({ settings, status }: { settings: Record<Key, InstanceSetting>; status: SignupStatus }) {
  const g = t.settings.signup;
  if (status.blocker === "disabled") return null;
  if (status.blocker)
    return (
      <p className="alert alert-warn invite-note" role="note" id="signup-blocked">
        <Icon name="info" />
        <span>
          {g.blocked[status.blocker]}{" "}
          {status.blocker === "mail" && <Link href="/admin/settings/email">{g.setUpMail}</Link>}
        </span>
      </p>
    );
  return (
    <>
      <p className="muted small" id="signup-open">
        {g.open({
          accounts: status.accounts,
          maxAccounts: settings.signup_max_accounts.value ?? "",
          emails: status.emails_today,
          maxEmails: settings.signup_daily_emails.value ?? "",
          all: status.all_emails_today,
        })}
      </p>
      {!status.limits_visitors && <p className="muted small">{g.noVisitorLimit}</p>}
    </>
  );
}
