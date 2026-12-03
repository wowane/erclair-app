"use client";

import { useEffect } from "react";

import { Icon } from "@/components/ui/Icon";
import { useAction } from "@/components/ui/useAction";
import { t } from "@/i18n";
import { call } from "@/lib/api/client";
import type { InstanceSetting } from "@/lib/api/types";
import { toast } from "@/lib/toast";

/** Saves one setting. Returns an error message, or null when saved. */
export function useSave(key: InstanceSetting["key"]) {
  const { busy, error, done, run } = useAction();
  const save = (value: string) => run(() => call("PUT", "/admin/settings", { [key]: value }));
  return { busy, error: error?.message ?? null, saved: done, save };
}

export function Note({ setting, free }: { setting: InstanceSetting; free: string }) {
  return setting.locked ? null : <p className="muted small">{free}</p>;
}

/** The lock next to a locked setting's label; the page explains it once (`LockLegend`). */
export function Lock({ setting }: { setting: InstanceSetting }) {
  return setting.locked ? (
    <span
      className="lock-mark"
      title={t.settings.general.lockedLegend}
      role="img"
      aria-label={t.settings.general.lockedLegend}
    >
      <Icon name="lock" />
    </span>
  ) : null;
}

/** One legend for every lock on the page. */
export function LockLegend({ settings }: { settings: InstanceSetting[] }) {
  if (!settings.some((s) => s.locked)) return null;
  return (
    <p className="lock-legend muted small">
      <Icon name="lock" />
      {t.settings.general.lockedLegend}
    </p>
  );
}

/** Floats the outcome of a save (error or "saved") above the page; nothing is rendered in the form. */
export function Feedback({ error, saved }: { error: string | null; saved: boolean }) {
  useEffect(() => {
    if (error) toast.error(error);
  }, [error]);
  useEffect(() => {
    if (saved) toast.success(t.settings.general.saved);
  }, [saved]);
  return null;
}
