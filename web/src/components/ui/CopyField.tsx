"use client";

import { useState } from "react";

import { t } from "@/i18n";
import { copyText } from "@/lib/api/client";

import { Icon } from "./Icon";

export function CopyButton({ value, label }: { value: string; label: string }) {
  const [done, setDone] = useState(false);
  async function copy() {
    await copyText(value);
    setDone(true);
    setTimeout(() => setDone(false), 1600);
  }
  return (
    <button type="button" className="btn btn-icon" onClick={copy} title={t.common.copy(label)}>
      <Icon name={done ? "check" : "copy"} label={done ? t.common.copied : t.common.copy(label)} />
    </button>
  );
}

export function CopyField({
  k,
  value,
  display,
  fresh,
  masked,
}: {
  k: string;
  value: string;
  display?: React.ReactNode;
  fresh?: boolean;
  masked?: boolean;
}) {
  return (
    <div className={`cfield ${fresh ? "fresh" : ""}`}>
      <span className="k">{k}</span>
      <span className={`v ${masked ? "masked" : ""}`}>{display ?? value}</span>
      {masked ? <span /> : <CopyButton value={value} label={k.toLowerCase()} />}
    </div>
  );
}
