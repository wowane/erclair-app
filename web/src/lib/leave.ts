/** Which clicks on a link would take the app to another screen, for what must ask first (unsaved changes). */

type Click = Pick<MouseEvent, "button" | "metaKey" | "ctrlKey" | "shiftKey" | "altKey" | "defaultPrevented">;
type LinkTarget = { href: string; target: string; download: boolean };

/** The path a click leads to when it leaves the current page in this tab, else `null`: new tab or window, download,
 *  same page, or another site (a full page load, which `beforeunload` already covers). */
export function leavingTo(click: Click, link: LinkTarget, current: string): string | null {
  if (click.defaultPrevented || click.button !== 0) return null;
  if (click.metaKey || click.ctrlKey || click.shiftKey || click.altKey) return null;
  if (link.download || (link.target && link.target !== "_self")) return null;
  const from = new URL(current);
  const to = new URL(link.href, from);
  if (to.origin !== from.origin || (to.pathname === from.pathname && to.search === from.search)) return null;
  return `${to.pathname}${to.search}${to.hash}`;
}
