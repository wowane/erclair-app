"use client";

import { t } from "@/i18n";

/** A setting row that shows or hides one thing. */
export function ShownToggle({
  id,
  label,
  hint,
  value,
  onChange,
}: {
  id: string;
  label: string;
  hint: string;
  value: boolean;
  onChange: (value: boolean) => void;
}) {
  return (
    <div className="setting">
      <div>
        <span className="setting-label" id={`${id}-label`}>
          {label}
        </span>
        <p className="muted small">{hint}</p>
      </div>
      <div className="setting-control">
        <div className="seg" role="radiogroup" aria-labelledby={`${id}-label`} id={id}>
          {[true, false].map((v) => (
            <button
              key={String(v)}
              type="button"
              role="radio"
              aria-checked={value === v}
              aria-pressed={value === v}
              data-value={String(v)}
              onClick={() => onChange(v)}
            >
              {v ? t.branding.shown : t.branding.hidden}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
