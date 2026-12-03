"use client";

import { useState } from "react";

import { Feedback, useSave } from "@/components/admin/SettingsParts";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";

/** Saving an empty field removes the script. */
export function AnalyticsEditor({ initial }: { initial: string }) {
  const a = t.settings.analytics;
  const { busy, error, saved, save } = useSave("analytics_script");
  const [value, setValue] = useState(initial);
  const [stored, setStored] = useState(initial);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    const next = value.trim();
    if (await save(next)) {
      setValue(next);
      setStored(next);
    }
  }

  return (
    <form className="stack" onSubmit={onSubmit} noValidate>
      <label className="setting-label" htmlFor="analytics-script">
        {a.label}
      </label>
      <textarea
        id="analytics-script"
        className="input code-input"
        rows={10}
        maxLength={20000}
        spellCheck={false}
        autoCapitalize="none"
        autoCorrect="off"
        placeholder={'<script defer src="https://…/script.js" data-website-id="…"></script>'}
        value={value}
        disabled={busy}
        onChange={(e) => setValue(e.target.value)}
      />
      <p className="muted small">{a.scope}</p>
      <p className="alert alert-warn" role="note">
        <Icon name="info" />
        {a.warning}
      </p>
      <div>
        <button type="submit" className="btn" disabled={busy || value.trim() === stored}>
          {busy && <span className="spinner" />}
          {t.settings.mail.save}
        </button>
      </div>
      <Feedback error={error} saved={saved} />
    </form>
  );
}
