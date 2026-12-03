/** The camera counts as connected when it logged in within this window. */
export const LIVE_WINDOW_MS = 10 * 60 * 1000;

export function cameraIsLive(lastLogin: string | null | undefined, now = Date.now()): boolean {
  return Boolean(lastLogin) && now - new Date(lastLogin!).getTime() < LIVE_WINDOW_MS;
}
