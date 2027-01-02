/** Pages whose address is a credential (invitation, sign-up, new address, password reset): a tracker would send it to a third party.
 *  The analytics settings page is left out too, so a snippet that breaks the app can still be removed. */
const UNTRACKED = [
  /^\/invite\//,
  /^\/signup\//,
  /^\/confirm-email\//,
  /^\/reset-password\//,
  /^\/admin\/settings\/analytics$/,
];

export const isTracked = (pathname: string): boolean => !UNTRACKED.some((path) => path.test(pathname));

/** Vendors hand out `<script>` tags; anything else is taken as bare JavaScript. */
export const isMarkup = (snippet: string): boolean => snippet.trimStart().startsWith("<");
