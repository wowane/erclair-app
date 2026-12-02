import nextPackage from "next/package.json";

import { getLocale } from "@/i18n";

import type { ConfigEntry, ServiceInfo } from "@/lib/api/types";

type Env = Record<string, string | undefined>;

import { DEFAULT_API_URL } from "@/lib/api/url";

export { DEFAULT_API_URL };

/** The web service as shown on the system page: same entry shape as the API and the worker.
 *  The web holds no secret today; add new variables here with `secret: true` if one appears. */
export function webInfo(env: Env = process.env, node = process.version): ServiceInfo {
  const runtime = (name: string, value: string): ConfigEntry => ({
    group: "runtime",
    name,
    value,
    secret: false,
    set: null,
    default: false,
  });
  const variable = (group: string, name: string, fallback: string): ConfigEntry => ({
    group,
    name,
    value: env[name] || fallback,
    secret: false,
    set: null,
    default: !env[name],
  });
  return {
    version: appVersion(env),
    started_at: null,
    config: [
      runtime("Node.js", node.replace(/^v/, "")),
      runtime("Next.js", nextPackage.version),
      variable("runtime", "NODE_ENV", "development"),
      // Read at run time: report the language actually in use (the variable, else the one saved in the admin).
      {
        group: "ui",
        name: "WEB_LOCALE",
        value: getLocale(),
        secret: false,
        set: null,
        default: !env.WEB_LOCALE?.trim(),
      },
      variable("api", "WEB_API_URL", DEFAULT_API_URL),
    ],
  };
}

/** `APP_VERSION` baked into the image by CI (`X.Y.Z` or `pr-<n>-<sha>`), else `dev` (Docker Compose). */
export function appVersion(env: Env = process.env): string {
  return env.APP_VERSION || "dev";
}
