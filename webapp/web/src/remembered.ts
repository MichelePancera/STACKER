/*
 * What was last read for a list (a bank's questions, its issues, its drafts), remembered in
 * this browser so the list shows at once next time, even after the app was closed (Michele,
 * 2026-11-09: "each time we load something like To do, In progress, Issues, it reloads").
 * The page still asks again in the background and swaps in the answer when it comes; the
 * remembered one is only what shows meanwhile, with when it was read beside it.
 *
 * Two layers: a map for this window (so a render never parses JSON twice and the same object
 * comes back each time, which keeps React's dependency checks quiet), and localStorage for
 * the next session. Storage can be full or blocked: then it is remembered for this window only.
 */

/* The key's prefix; the version changes if what is stored changes shape (old ones are then ignored). */
const PREFIX = "stacker.remembered.v1:";

export interface Remembered<T> {
  data: T;
  /* When it was read (ms since 1970). */
  at: number;
}

const inWindow = new Map<string, Remembered<unknown> | null>();

/* The last answer kept under `name`, or null when none. */
export function recall<T>(name: string): Remembered<T> | null {
  if (inWindow.has(name)) return inWindow.get(name) as Remembered<T> | null;
  let found: Remembered<T> | null = null;
  try {
    const raw = localStorage.getItem(PREFIX + name);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (parsed && typeof parsed.at === "number" && "data" in parsed) found = parsed;
    }
  } catch { /* blocked or not JSON: nothing remembered */ }
  inWindow.set(name, found);
  return found;
}

/* Keep `data` as the last answer under `name`, read now. */
export function remember<T>(name: string, data: T): void {
  const kept = { data, at: Date.now() };
  inWindow.set(name, kept);
  try { localStorage.setItem(PREFIX + name, JSON.stringify(kept)); } catch { /* full or blocked: this window only */ }
}

/* Forget it (the thing it described is gone, e.g. the bank no longer exists). */
export function forgetRemembered(name: string): void {
  inWindow.set(name, null);
  try { localStorage.removeItem(PREFIX + name); } catch { /* fine */ }
}
