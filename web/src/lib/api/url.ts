/** Where the Flask API listens, as the web server reaches it (the browser goes through the `/api/*` rewrite).
 *  Same default as the rewrite in next.config.ts. */
export const DEFAULT_API_URL = "http://localhost:5001";
export const API_URL = process.env.WEB_API_URL ?? DEFAULT_API_URL;
