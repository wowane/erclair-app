"use client";

import { useRef, useState } from "react";

import { ConfirmButton } from "@/components/ui/ConfirmButton";
import { Icon } from "@/components/ui/Icon";
import { useAction } from "@/components/ui/useAction";
import { t } from "@/i18n";
import { call } from "@/lib/api/client";
import type { MailBanner } from "@/lib/api/types";
import { toBase64 } from "@/lib/files";

/** The picture at the top of every e-mail with a link: replaced or removed here, saved at once. */
export function MailBannerRow({ banner, onChange }: { banner: MailBanner; onChange: (next: MailBanner) => void }) {
  const c = t.mailTemplates.banner;
  const picker = useRef<HTMLInputElement>(null);
  const [path, setPath] = useState(banner.path);
  const { busy, error, run } = useAction();

  const apply = (next: MailBanner) => {
    setPath(next.path);
    onChange(next);
  };

  return (
    <div className="stack">
      <div className="banner-row" id="mail-banner">
        {path && <img src={path} alt={c.alt} className="banner-thumb" />}
        <div className="banner-info">
          <strong>{c.title}</strong>
          <span className="muted small">{banner.custom ? c.isCustom : path ? c.isDefault : c.none}</span>
          <span className="muted small">
            {c.hint} {c.common}
          </span>
        </div>
        <div className="banner-actions">
          <input
            ref={picker}
            type="file"
            accept="image/png,image/jpeg"
            hidden
            id="mail-banner-file"
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (file)
                run(async () =>
                  apply(await call<MailBanner>("PUT", "/admin/mail/banner", { image: await toBase64(file) })),
                );
            }}
          />
          <button
            type="button"
            className="btn btn-ghost btn-sm"
            disabled={busy}
            onClick={() => picker.current?.click()}
          >
            {busy && <span className="spinner" />}
            {c.replace}
          </button>
          {banner.custom && (
            <ConfirmButton
              className="btn btn-quiet btn-sm"
              id="mail-banner-restore"
              title={c.restoreTitle}
              body={c.restoreBody}
              confirmLabel={c.restore}
              danger
              onConfirm={async () => apply(await call<MailBanner>("DELETE", "/admin/mail/banner"))}
            >
              {c.restore}
            </ConfirmButton>
          )}
        </div>
      </div>
      {error && (
        <p className="alert alert-warn" role="alert" id="mail-banner-error">
          <Icon name="alert" />
          {error.message}
        </p>
      )}
    </div>
  );
}
