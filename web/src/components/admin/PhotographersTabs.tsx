"use client";

import { useState } from "react";

import { InvitationsPanel } from "@/components/admin/InvitationsPanel";
import { t } from "@/i18n";
import type { Invitation } from "@/lib/api/types";

type Tab = "list" | "invitations";

/** Photographers and their invitations side by side. `list` is the server-rendered photographer list. */
export function PhotographersTabs({
  list,
  count,
  invitations,
  mailReady,
}: {
  list: React.ReactNode;
  count: number;
  invitations: Invitation[];
  mailReady: boolean;
}) {
  const tabs = t.settings.photographers.tabs;
  const [tab, setTab] = useState<Tab>("list");
  const [pending, setPending] = useState(invitations.filter((i) => i.status === "pending").length);

  return (
    <div className="stack">
      <div className="tabs" role="tablist" aria-label={t.settings.sections.photographers}>
        {(["list", "invitations"] as const).map((k) => (
          <button
            key={k}
            type="button"
            role="tab"
            id={`tab-${k}`}
            aria-selected={tab === k}
            aria-controls={`panel-${k}`}
            onClick={() => setTab(k)}
          >
            {tabs[k]}
            <span className="count">{k === "list" ? count : pending}</span>
          </button>
        ))}
      </div>
      <div role="tabpanel" id="panel-list" aria-labelledby="tab-list" hidden={tab !== "list"}>
        {list}
      </div>
      <div role="tabpanel" id="panel-invitations" aria-labelledby="tab-invitations" hidden={tab !== "invitations"}>
        <InvitationsPanel
          initial={invitations}
          mailReady={mailReady}
          showList={tab === "invitations"}
          onChange={(items) => setPending(items.filter((i) => i.status === "pending").length)}
        />
      </div>
    </div>
  );
}
