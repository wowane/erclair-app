"use client";

import { useRouter } from "next/navigation";
import { startTransition, useEffect } from "react";

import { Icon } from "@/components/ui/Icon";
import { t } from "@/i18n";

/** What a signed-in page shows when its data cannot be loaded (API or a service behind it down): the message and
 *  a retry, inside the usual top bar. Without it Next shows a blank generic error and the user learns nothing.
 *  The reason itself stays in the server logs: only its `digest` reference reaches the browser. */
export default function PageError({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  const router = useRouter();
  const e = t.errors.page;

  useEffect(() => {
    console.error(error);
  }, [error]);

  function retry() {
    // Re-run the server components, then clear the boundary once the new tree is ready.
    startTransition(() => {
      router.refresh();
      reset();
    });
  }

  return (
    <main className="page">
      <div className="empty" role="alert" id="page-error">
        <Icon name="alert" className="empty-icon" />
        <h3>{e.title}</h3>
        <p>{e.text}</p>
        <button type="button" className="btn" onClick={retry}>
          <Icon name="refresh" />
          {e.retry}
        </button>
        {error.digest && (
          <p className="muted small">
            {e.reference} <code className="mono">{error.digest}</code>
          </p>
        )}
      </div>
    </main>
  );
}
