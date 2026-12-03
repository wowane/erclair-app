import Link from "next/link";

import { GO_PREV } from "@/lib/transitions";

import { Icon } from "./Icon";

/** The way back from a sub-page: an icon-only round button on the same line as the page title.
 *  `label` names the screen it returns to (tooltip and screen readers). Pair it with `<EdgeSwipeBack>` on touch. */
export function BackButton({ href, label }: { href: string; label: string }) {
  return (
    <Link href={href} className="back-round" aria-label={label} title={label} transitionTypes={[GO_PREV]}>
      <Icon name="chevronLeft" />
    </Link>
  );
}
