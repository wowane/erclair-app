"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Feedback, Lock, Note, useSave } from "@/components/admin/SettingsParts";
import { t } from "@/i18n";
import type { InstanceSetting } from "@/lib/api/types";

/** `refresh`: the page shows something the API derives from the setting, so it is read again once saved. */
type Common = { setting: InstanceSetting; id: string; label: string; free: string; refresh?: boolean };

/** A setting that is a whole number, with its own Save button. */
export function NumberSetting({
  setting,
  id,
  label,
  free,
  unit,
  range,
  min,
  max,
  refresh,
}: Common & { unit?: string; range: string; min: number; max: number }) {
  const router = useRouter();
  const { busy, error, saved, save } = useSave(setting.key);
  const [value, setValue] = useState(setting.value ?? "");
  const number = Number(value);
  const valid = value.trim() !== "" && Number.isInteger(number) && number >= min && number <= max;

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (valid && (await save(String(number))) && refresh) router.refresh();
  }

  return (
    <form className="stack" onSubmit={onSubmit} noValidate>
      <div className="setting">
        <div>
          <label className="setting-label" htmlFor={id}>
            {label}
          </label>
          <Note setting={setting} free={free} />
        </div>
        <div className="setting-control">
          <Lock setting={setting} />
          <input
            id={id}
            className="input"
            style={{ maxWidth: 96 }}
            type="number"
            inputMode="numeric"
            min={min}
            max={max}
            value={value}
            disabled={setting.locked || busy}
            aria-invalid={!valid}
            onChange={(e) => setValue(e.target.value)}
          />
          {unit && <span className="muted">{unit}</span>}
          {!setting.locked && (
            <button type="submit" className="btn" disabled={busy || !valid || value === setting.value}>
              {busy && <span className="spinner" />}
              {t.settings.mail.save}
            </button>
          )}
        </div>
      </div>
      {!valid && <p className="muted small">{range}</p>}
      <Feedback error={error} saved={saved} />
    </form>
  );
}

/** A setting that is on or off, saved when picked. */
export function YesNoSetting({ setting, id, label, free, on, off, refresh }: Common & { on: string; off: string }) {
  const router = useRouter();
  const { busy, error, saved, save } = useSave(setting.key);
  const [value, setValue] = useState(setting.value ?? "false");

  async function pick(next: string) {
    if (next === value || setting.locked || busy) return;
    const previous = value;
    setValue(next);
    if (!(await save(next))) setValue(previous);
    else if (refresh) router.refresh();
  }

  return (
    <div className="stack">
      <div className="setting">
        <div>
          <span className="setting-label" id={`${id}-label`}>
            {label}
          </span>
          <Note setting={setting} free={free} />
        </div>
        <div className="setting-control">
          <Lock setting={setting} />
          <div className="seg" role="radiogroup" aria-labelledby={`${id}-label`} id={id}>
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
                {v === "true" ? on : off}
              </button>
            ))}
          </div>
        </div>
      </div>
      <Feedback error={error} saved={saved} />
    </div>
  );
}
