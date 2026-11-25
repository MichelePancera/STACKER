/*
 * Who is on a draft while it is edited by hand (issue #63). The editor saves through its own idle
 * sitting, so it asks the server about the conversation on the draft's branch instead: while one
 * works (a build round, a Planner turn), Save draft waits; while one is on the draft at all, the
 * editor's Add to bank waits too (add it from that conversation's review). The server refuses the
 * same way (webapp/server/run_host.py's hand_edit_refused); this only says so before the click.
 *
 * Asked every few seconds while the editor is open on a draft: the answer comes from the server's
 * memory, no git or GitHub call. A failed read says nothing, and the server's check still holds.
 */
import { useEffect, useState } from "react";
import { workApi } from "../api";

export interface DraftAtWork {
  /** The conversation on the draft (its sitting), null when there is none. */
  sitting: string | null;
  /** Whether it is working now, rather than waiting for you. */
  working: boolean;
}

const EVERY_MS = 3000;
const NOBODY: DraftAtWork = { sitting: null, working: false };

export function useDraftAtWork(bank: string, branch: string | null | undefined, ownSitting: string | null | undefined): DraftAtWork {
  const [atWork, setAtWork] = useState<DraftAtWork>(NOBODY);
  useEffect(() => {
    setAtWork(NOBODY);
    if (!branch || !ownSitting) return;
    let gone = false;
    const ask = () => workApi.draftAtWork(bank, branch, ownSitting).then(
      (r) => { if (!gone) setAtWork((was) => (was.sitting === r.sitting && was.working === r.working ? was : r)); },
      () => undefined);
    ask();
    const timer = window.setInterval(ask, EVERY_MS);
    return () => { gone = true; window.clearInterval(timer); };
  }, [bank, branch, ownSitting]);
  return atWork;
}

/** Why Save draft waits, in words beside it; undefined when it can save. */
export function saveWaits(atWork: DraftAtWork): string | undefined {
  return atWork.working ? "The AI is working on this draft. Save once it's your turn to reply" : undefined;
}

/** Why the editor's Add to bank waits; undefined when it can add. */
export function addWaits(atWork: DraftAtWork): string | undefined {
  return atWork.working ? saveWaits(atWork)
    : atWork.sitting ? "The Planner is still on this draft: add it from its review" : undefined;
}

/*
 * What Send to the Planner says for you, after saving your edit: the Planner gets what changed as a
 * BRANCH UPDATE ahead of these words (agents/planning_session.py), so they only need to hand it
 * the turn. DRAFT words, for Michele (Claude, 2026-11-25).
 */
export const SENT_TO_PLANNER = "I changed the draft by hand. Look at my changes and tell me what you think.";

/** Why Send to the Planner waits; undefined when it can send. */
export function sendWaits(atWork: DraftAtWork): string | undefined {
  return atWork.working ? "The AI is working on this draft. Send once it's your turn to reply" : undefined;
}
