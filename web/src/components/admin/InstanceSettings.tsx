"use client";

import { useState } from "react";
import { Feedback, Lock, Note, useSave } from "@/components/admin/SettingsParts";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import type { InstanceSetting } from "@/lib/api/types";

/** Interface language: applies to everyone, so the page reloads in the new language once saved. */
export function LanguageSetting({ setting }: { setting: InstanceSetting }) {
  const g = t.settings.general;
  const { busy, error, save } = useSave("locale");
  const [value, setValue] = useState(setting.value ?? "");

  async function pick(next: string) {
    if (next === value || setting.locked || busy) return;
    if (await save(next)) {
      setValue(next);
      window.location.reload(); // every component reads its copy once: a full reload is the safe switch
    }
  }

  return (
    <div className="stack">
      <div className="setting">
        <div>
          <span className="setting-label" id="general-locale-label">
            {g.language.label}
          </span>
          <Note setting={setting} free={g.language.free} />
        </div>
        <div className="setting-control">
          <Lock setting={setting} />
          <div className="seg" role="radiogroup" aria-labelledby="general-locale-label" id="general-locale">
            {(setting.choices ?? []).map((l) => (
              <button
                key={l}
                type="button"
                role="radio"
                aria-checked={l === value}
                aria-pressed={l === value}
                data-value={l}
                disabled={setting.locked || busy}
                onClick={() => pick(l)}
              >
                {g.language.names[l as keyof typeof g.language.names] ?? l}
              </button>
            ))}
          </div>
        </div>
      </div>
      <Feedback error={error} saved={false} />
    </div>
  );
}

/** Camera time zone: picked from the zones the runtime knows, saved on change. */
export function TimezoneSetting({ setting, zones }: { setting: InstanceSetting; zones: string[] }) {
  const g = t.settings.general;
  const { busy, error, saved, save } = useSave("camera_timezone");
  const [value, setValue] = useState(setting.value ?? "");
  const options = zones.includes(value) ? zones : [value, ...zones];

  async function pick(next: string) {
    const previous = value;
    setValue(next);
    if (!(await save(next))) setValue(previous);
  }

  return (
    <div className="stack">
      <div className="setting">
        <div>
          <label className="setting-label" htmlFor="general-timezone">
            {g.timezone.label}
          </label>
          <Note setting={setting} free={g.timezone.free} />
        </div>
        <div className="setting-control">
          <Lock setting={setting} />
          <select
            id="general-timezone"
            className="input"
            value={value}
            disabled={setting.locked || busy}
            onChange={(e) => pick(e.target.value)}
          >
            {options.map((z) => (
              <option key={z} value={z}>
                {z}
              </option>
            ))}
          </select>
        </div>
      </div>
      <Feedback error={error} saved={saved} />
    </div>
  );
}

/** How long an invitation link works, in days. Applies to invitations created or sent again from then on. */
export function InvitationDaysSetting({ setting }: { setting: InstanceSetting }) {
  const g = t.settings.invitations;
  const { busy, error, saved, save } = useSave("invitation_days");
  const [value, setValue] = useState(setting.value ?? "");
  const days = Number(value);
  const valid = Number.isInteger(days) && days >= 1 && days <= 90;

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (valid) await save(String(days));
  }

  return (
    <form className="stack" onSubmit={onSubmit} noValidate>
      <div className="setting">
        <div>
          <label className="setting-label" htmlFor="general-invitation-days">
            {g.label}
          </label>
          <Note setting={setting} free={g.free} />
        </div>
        <div className="setting-control">
          <Lock setting={setting} />
          <input
            id="general-invitation-days"
            className="input"
            style={{ maxWidth: 96 }}
            type="number"
            inputMode="numeric"
            min={1}
            max={90}
            value={value}
            disabled={setting.locked || busy}
            aria-invalid={!valid}
            onChange={(e) => setValue(e.target.value)}
          />
          <span className="muted">{g.unit}</span>
          {!setting.locked && (
            <button type="submit" className="btn" disabled={busy || !valid || value === setting.value}>
              {busy && <span className="spinner" />}
              {t.settings.mail.save}
            </button>
          )}
        </div>
      </div>
      {!valid && <p className="muted small">{g.range}</p>}
      <Feedback error={error} saved={saved} />
    </form>
  );
}

/** The address people open in their browser: invitation links start with it. */
export function PublicUrlSetting({ setting }: { setting: InstanceSetting }) {
  const g = t.settings.publicUrl;
  const { busy, error, saved, save } = useSave("public_url");
  const [value, setValue] = useState(setting.value ?? "");
  const local = /^https?:\/\/(localhost|127\.|\[::1\])/.test(value);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    await save(value);
  }

  return (
    <form className="stack" onSubmit={onSubmit} noValidate>
      <div className="setting">
        <div>
          <label className="setting-label" htmlFor="general-public-url">
            {g.label}
          </label>
        </div>
        <div className="setting-control">
          <Lock setting={setting} />
          <input
            id="general-public-url"
            className="input"
            type="url"
            inputMode="url"
            autoCapitalize="none"
            spellCheck={false}
            value={value}
            disabled={setting.locked || busy}
            onChange={(e) => setValue(e.target.value)}
          />
          {!setting.locked && (
            <button type="submit" className="btn" disabled={busy || value === setting.value}>
              {busy && <span className="spinner" />}
              {t.settings.mail.save}
            </button>
          )}
        </div>
      </div>
      {local && (
        <p className="alert alert-warn" role="note">
          <Icon name="info" />
          {g.localWarning}
        </p>
      )}
      <Feedback error={error} saved={saved} />
    </form>
  );
}

/** Whether every account must have a second factor. Takes effect for everyone as soon as it is saved. */
export function RequireTwoFactorSetting({ setting }: { setting: InstanceSetting }) {
  const g = t.mfa.setting;
  const { busy, error, saved, save } = useSave("require_2fa");
  const [value, setValue] = useState(setting.value ?? "false");

  async function pick(next: string) {
    if (next === value || setting.locked || busy) return;
    const previous = value;
    setValue(next);
    if (!(await save(next))) setValue(previous);
  }

  return (
    <div className="stack">
      <div className="setting">
        <div>
          <span className="setting-label" id="general-require-2fa-label">
            {g.label}
          </span>
          <Note setting={setting} free={g.free} />
        </div>
        <div className="setting-control">
          <Lock setting={setting} />
          <div className="seg" role="radiogroup" aria-labelledby="general-require-2fa-label" id="general-require-2fa">
            {["false", "true"].map((v) => (
              <button
                key={v}
                type="button"
                role="radio"
                aria-checked={v === value}
                aria-pressed={v === value}
                data-value={v}
                disabled={setting.locked || busy}
                onClick={() => pick(v)}
              >
                {v === "true" ? g.on : g.off}
              </button>
            ))}
          </div>
        </div>
      </div>
      <Feedback error={error} saved={saved} />
    </div>
  );
}
