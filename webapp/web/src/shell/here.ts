/*
 * Tells the server somebody is using the app, at most every 20 seconds: the checks it runs by itself wait for nobody to be
 * there (agents/idle_checks.py). The first move after a pause is told at once, so they stop at once.
 */
import { settingsApi } from "../api";

const EVERY_MS = 20_000;
let last = 0;
export function tellWhenHere(): () => void {
  const here = () => {
    if (Date.now() - last < EVERY_MS) return;
    last = Date.now();
    settingsApi.here().catch(() => {});
  };
  const signs = ["pointerdown", "pointermove", "keydown", "wheel"] as const;
  signs.forEach((sign) => window.addEventListener(sign, here, { passive: true, capture: true }));
  return () => signs.forEach((sign) => window.removeEventListener(sign, here, { capture: true }));
}
