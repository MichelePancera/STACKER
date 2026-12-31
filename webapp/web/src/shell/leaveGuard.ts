/*
 * Leaving a page with unsaved edits asks first, however you leave (the walk round of
 * 2026-10-30: the top bar and the browser's Back left the editor at once, and the edit was
 * gone). Every move inside the app goes through the router (App.tsx is a data router), so one
 * blocker sees them all: the top bar, a Next step, a back link, the chat moving the screen,
 * the browser's Back and Forward. Closing the tab or reloading stays the browser's own
 * question (beforeunload, kept by each page).
 *
 * Usage, in a page with edits:
 *   const guard = useLeaveGuard(dirty);
 *   ...
 *   <LeaveDialog guard={guard} changes={n} />      (shell/LeaveDialog.tsx; or a dialog of its own while guard.asking,
 *                                                   as the editor's, which also offers Save draft)
 * `dirty` may be a function, read at the moment of the move, for a page whose edits live in a
 * ref (the editor's boxes). A move the page makes itself after a save (to the draft's own
 * address) goes through with guard.letGo() just before it.
 */
import { useCallback, useLayoutEffect, useRef } from "react";
import { useBlocker, type Location } from "react-router";

export interface LeaveGuard {
  /* A move away is held, waiting for the person's answer. */
  asking: boolean;
  /* Go on with the held move (after throwing the edits away, or saving them). */
  leave: () => void;
  /* Stay: the held move is dropped. */
  stay: () => void;
  /* The page's own next move goes through without asking (a save that moves the page). */
  letGo: () => void;
}

/* Whether two addresses are the same page: by default, the same path (a tab of the page, ?agent=, stays). */
export type SamePage = (from: Location, to: Location) => boolean;
const samePath: SamePage = (from, to) => from.pathname === to.pathname;

export function useLeaveGuard(dirty: boolean | (() => boolean), same: SamePage = samePath): LeaveGuard {
  // Read at the moment of the move: the latest render's values.
  const dirtyNow = useRef(dirty);
  const sameNow = useRef(same);
  useLayoutEffect(() => { dirtyNow.current = dirty; sameNow.current = same; });
  const free = useRef(false);
  const shouldBlock = useCallback(({ currentLocation, nextLocation }: { currentLocation: Location; nextLocation: Location }) => {
    if (free.current) { free.current = false; return false; }
    const d = dirtyNow.current;
    if (!(typeof d === "function" ? d() : d)) return false;
    return !sameNow.current(currentLocation, nextLocation);
  }, []);
  const blocker = useBlocker(shouldBlock);
  const asking = blocker.state === "blocked";
  // One held move goes on once: thrown away and noticed as "nothing left to lose" in the same moment, it was let go twice.
  const going = useRef(false);
  useLayoutEffect(() => { if (!asking) going.current = false; });
  return {
    asking,
    leave: () => { if (blocker.state === "blocked" && !going.current) { going.current = true; blocker.proceed(); } },
    stay: () => { if (blocker.state === "blocked") blocker.reset(); },
    letGo: () => { free.current = true; },
  };
}
