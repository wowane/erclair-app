"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

/** Re-render server data every few seconds while the tab is visible: new photos show up live. */
export function AutoRefresh({ seconds = 8 }: { seconds?: number }) {
  const router = useRouter();
  useEffect(() => {
    const id = setInterval(() => {
      if (document.visibilityState === "visible") router.refresh();
    }, seconds * 1000);
    return () => clearInterval(id);
  }, [router, seconds]);
  return null;
}
