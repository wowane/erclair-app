"use client";

import { useEffect, useState } from "react";

import { t } from "@/i18n";
import { COLOR_KEYS, isHex, legible, type ThemeColors } from "@/lib/palette";

/** The three colours of a custom palette, picked or typed. A pick that would not stay legible is kept as typed and
 *  the colour used instead is shown beside it. */
export function CustomColors({ colors, onChange }: { colors: ThemeColors; onChange: (next: ThemeColors) => void }) {
  const c = t.branding.theme.custom;
  const used = legible(colors);
  return (
    <fieldset className="custom-colors" id="custom-colors">
      <legend className="sr-only">{c.name}</legend>
      {COLOR_KEYS.map((key) => (
        <ColorField
          key={key}
          id={`color-${key}`}
          label={c.fields[key].label}
          hint={c.fields[key].hint}
          codeLabel={c.code(c.fields[key].label)}
          value={colors[key]}
          adjusted={used[key] === colors[key].toLowerCase() ? null : c.adjusted(used[key])}
          used={used[key]}
          onChange={(value) => onChange({ ...colors, [key]: value })}
        />
      ))}
    </fieldset>
  );
}

function ColorField({
  id,
  label,
  hint,
  codeLabel,
  value,
  used,
  adjusted,
  onChange,
}: {
  id: string;
  label: string;
  hint: string;
  codeLabel: string;
  value: string;
  used: string;
  adjusted: string | null;
  onChange: (value: string) => void;
}) {
  // What is being typed, which is not a colour until it is complete.
  const [text, setText] = useState(value);
  useEffect(() => setText(value), [value]);

  function type(next: string) {
    setText(next);
    const code = next.trim().replace(/^#?/, "#").toLowerCase();
    if (isHex(code)) onChange(code);
  }

  return (
    <div className="color-field">
      <input type="color" id={id} className="color-swatch" value={value} onChange={(e) => onChange(e.target.value)} />
      <div className="color-info">
        <label htmlFor={id}>{label}</label>
        <span className="muted small">{hint}</span>
        {adjusted && (
          <span className="color-adjusted small" role="status">
            <i style={{ background: used }} aria-hidden="true" />
            {adjusted}
          </span>
        )}
      </div>
      <input
        className="input mono color-code"
        id={`${id}-code`}
        aria-label={codeLabel}
        value={text}
        maxLength={7}
        spellCheck={false}
        autoCapitalize="none"
        aria-invalid={!isHex(text.trim().replace(/^#?/, "#"))}
        onChange={(e) => type(e.target.value)}
        onBlur={() => setText(value)}
      />
    </div>
  );
}
