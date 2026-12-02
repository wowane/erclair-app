"use client";

import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { type Draft, pickTheme } from "@/lib/brandingDraft";
import { paletteStyle, THEMES, type ThemeChoice, themeOf } from "@/lib/themes";

import { CustomColors } from "./CustomColors";
import { Section } from "./Section";

/** One card per theme, each painted with its own palette, then the admin's own colours. */
export function ThemeSection({
  draft,
  onChange,
  error,
}: {
  draft: Draft;
  onChange: (patch: Partial<Draft>) => void;
  error: string | null;
}) {
  const c = t.branding.theme;
  const pick = (theme: ThemeChoice) => onChange(pickTheme(draft, theme));
  // The custom card shows the colours it would start with.
  const custom = draft.colors ?? themeOf(draft.theme);
  return (
    <Section id="brand-theme" title={c.title} hint={c.hint}>
      <div className="theme-list" role="radiogroup" aria-label={c.label}>
        {THEMES.map(({ id }) => (
          <ThemeCard
            key={id}
            id={id}
            name={c.names[id] ?? id}
            checked={draft.theme === id}
            onPick={pick}
            style={paletteStyle(id, null)}
          />
        ))}
        <ThemeCard
          id="custom"
          name={c.custom.name}
          checked={draft.theme === "custom"}
          onPick={pick}
          style={paletteStyle("custom", custom)}
        />
      </div>
      {draft.theme === "custom" && draft.colors && (
        <CustomColors colors={draft.colors} onChange={(colors) => onChange({ colors })} />
      )}
      {error && (
        <span className="error" role="alert">
          {error}
        </span>
      )}
    </Section>
  );
}

function ThemeCard({
  id,
  name,
  checked,
  onPick,
  style,
}: {
  id: ThemeChoice;
  name: string;
  checked: boolean;
  onPick: (theme: ThemeChoice) => void;
  style: Record<string, string>;
}) {
  return (
    <label className="theme-card" data-theme={id} style={style}>
      <input type="radio" name="theme" value={id} checked={checked} onChange={() => onPick(id)} />
      <span className="theme-swatch" aria-hidden="true">
        <i>{id === "custom" && <Icon name="palette" />}</i>
        <em />
      </span>
      <span className="theme-name">{name}</span>
      {checked && (
        <span className="theme-check" aria-hidden="true">
          <Icon name="check" />
        </span>
      )}
    </label>
  );
}
