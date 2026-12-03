import type { Messages } from "../fr";

/** Shared words: app name, roles, navigation, time, plurals, footer, not-found page. */
export const core: Pick<
  Messages,
  "intl" | "tagline" | "roles" | "common" | "nav" | "time" | "units" | "plural" | "toast" | "footer" | "notFound"
> = {
  intl: "en-GB",
  tagline: "Shared in a flash.",
  roles: { admin: "Admin", photographer: "Photographer" },
  common: {
    cancel: "Cancel",
    copy: (what: string) => `Copy ${what}`,
    copied: "Copied",
    home: (app: string) => `${app}, home`,
    signOut: "Sign out",
  },
  nav: {
    main: "Main navigation",
    photographers: "Photographers",
    settings: "Administration",
    account: "My account",
    accountMenu: "Account menu",
    mySpace: "My space",
    albums: "Albums",
    journal: "Journal",
    live: "Live",
    device: "Camera",
  },
  time: { never: "never", justNow: "just now", today: "Today", yesterday: "Yesterday", underAMinute: "under 1 min" },
  units: ["B", "KB", "MB", "GB", "TB"],
  plural: { photo: ["photo", "photos"], file: ["file", "files"] },
  toast: { dismiss: "Dismiss notification" },
  footer: { site: "erclair website" },
  notFound: { title: "Page not found", text: "This link does not exist or no longer exists.", back: "Back to home" },
};
