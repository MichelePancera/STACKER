/*
 * Tells the server somebody is using the app, at most every 2 seconds: the checks it runs by itself wait for nobody to be
 * there (agents/idle_checks.py). The first move after a pause is told at once, so they stop at once.
 * Well under the 5 seconds after which they start: told every 20, they would have started under somebody's typing.
 */
import { type ApiError, settingsApi } from "../api";

const EVERY_MS = 2_000;
let last = 0;
export function tellWhenHere(): () => void {
  const here = () => {
    if (Date.now() - last < EVERY_MS) return;
    last = Date.now();
    settingsApi.here().catch((e: ApiError) => { if (e.status === 404 || e.status === 405) last = Infinity; });   // a server without such checks: not told again
  };
  const signs = ["pointerdown", "pointermove", "keydown", "wheel"] as const;
  signs.forEach((sign) => window.addEventListener(sign, here, { passive: true, capture: true }));
  return () => signs.forEach((sign) => window.removeEventListener(sign, here, { capture: true }));
}
