"use client";

import { createContext, useContext, useMemo, useState } from "react";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";

type Selection = {
  /** null: browsing; a set: selection mode. */
  selected: ReadonlySet<string> | null;
  setSelected: (next: ReadonlySet<string> | null) => void;
};

const Ctx = createContext<Selection | null>(null);

/** Holds the selection of a page's gallery so the entry button (page header) and the gallery
 *  (grid, floating bars) share it without the header becoming a client page. */
export function SelectionProvider({ children }: { children: React.ReactNode }) {
  const [selected, setSelected] = useState<ReadonlySet<string> | null>(null);
  const value = useMemo(() => ({ selected, setSelected }), [selected]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useSelection(): Selection {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useSelection needs a SelectionProvider");
  return ctx;
}

/** "Select" in the page header: icon only on phones (the label shows from 720 px). Hidden while selecting. */
export function SelectButton() {
  const { selected, setSelected } = useSelection();
  if (selected !== null) return null;
  return (
    <button
      type="button"
      className="btn btn-ghost btn-sm select-open"
      id="select-photos"
      title={t.photos.select}
      aria-label={t.photos.select}
      onClick={() => setSelected(new Set())}
    >
      <Icon name="check" />
      <span className="select-open-label">{t.photos.select}</span>
    </button>
  );
}
