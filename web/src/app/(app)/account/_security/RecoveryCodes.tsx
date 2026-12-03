"use client";

import { useBrand } from "@/components/brand/BrandProvider";
import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";
import { copyText } from "@/lib/api/client";
import { fileSlug } from "@/lib/brand";
import { toast } from "@/lib/toast";

/** Recovery codes, shown once right after they are drawn: copy, download, done. */
export function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const m = t.mfa.recovery;
  const brand = useBrand();
  return (
    <div className="mfa-codes stack" id="mfa-codes" role="status">
      <p>{m.shown}</p>
      <ul>
        {codes.map((c) => (
          <li key={c}>
            <code>{c}</code>
          </li>
        ))}
      </ul>
      <div className="row" style={{ gap: 8, flexWrap: "wrap" }}>
        <button
          type="button"
          className="btn btn-ghost"
          onClick={async () => {
            await copyText(codes.join("\n"));
            toast.success(t.common.copied);
          }}
        >
          <Icon name="copy" />
          {m.copy}
        </button>
        <button
          type="button"
          className="btn btn-ghost"
          onClick={() => {
            const url = URL.createObjectURL(new Blob([`${codes.join("\n")}\n`], { type: "text/plain" }));
            const a = document.createElement("a");
            a.href = url;
            a.download = `${fileSlug(brand.name)}-recovery-codes.txt`;
            a.click();
            URL.revokeObjectURL(url);
          }}
        >
          <Icon name="download" />
          {m.download}
        </button>
        <button type="button" className="btn" id="mfa-codes-done" onClick={onDone}>
          {m.done}
        </button>
      </div>
    </div>
  );
}
