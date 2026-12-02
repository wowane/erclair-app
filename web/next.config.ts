import type { NextConfig } from "next";

// The browser only ever talks to Next.js. `/api/*` is proxied to Flask, so the
// session cookie is first-party and no CORS is needed. Read at build time.
const API_URL = process.env.WEB_API_URL ?? "http://localhost:5001";

// WEB_LOCALE (UI language) is deliberately not inlined here: it is read at run time (src/i18n).

const config: NextConfig = {
  output: "standalone",
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
  },
};

export default config;
