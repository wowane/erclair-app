"use client";

import Link from "next/link";
import { useState } from "react";

import { t } from "@/i18n";
import type { MailBanner } from "@/lib/api/types";

import { MailBannerRow } from "./MailBannerRow";
import { type MailKind, MailTemplateEditor } from "./MailTemplateEditor";

const KINDS = ["invitation", "reset"] as const;

/** What the instance's e-mails look like: the banner they share, then one card per message with its editor. */
export function MailMessages({
  initial,
  banner: initialBanner,
}: {
  initial: Record<MailKind, string>;
  banner: MailBanner;
}) {
  const c = t.mailTemplates;
  const [banner, setBanner] = useState(initialBanner);

  return (
    <>
      <section className="card stack" id="mail-appearance" aria-labelledby="mail-appearance-title">
        <div>
          <h2 id="mail-appearance-title">{c.title}</h2>
          <p className="muted small">
            {c.appearance}{" "}
            <Link href="/admin/settings/customize" className="inline-link">
              {c.appearanceLink}
            </Link>
            .
          </p>
        </div>
        <MailBannerRow banner={banner} onChange={setBanner} />
      </section>
      {KINDS.map((k) => (
        <section key={k} className="card stack" id={`mail-message-${k}`} aria-labelledby={`mail-message-${k}-title`}>
          <div>
            <h2 id={`mail-message-${k}-title`}>{c[k].title}</h2>
            <p className="muted small">{c[k].hint}</p>
          </div>
          <MailTemplateEditor kind={k} initial={initial[k]} bannerPath={banner.path} />
        </section>
      ))}
    </>
  );
}
