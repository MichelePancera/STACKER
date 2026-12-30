/*
 * A question the Guide wrote is on the editor as soon as STACK takes it, while its author takes a second look at the
 * details (agents/guide_work.py's _new and _touched_up). For the editor: whether that is going on, and the number of
 * the last record that put this question's draft on show, so a form nobody has touched is read again when it moves.
 */
import { useMemo } from "react";
import { useChat } from "../chat/useChat";

export function useSecondLook(bank: string, path: string): { looking: boolean; written: number } {
  const { sitting } = useChat();
  const events = sitting?.events;
  const working = sitting?.state?.state === "working";
  return useMemo(() => {
    let looking = false, written = 0;
    for (const e of events ?? []) {
      const here = e.details?.relative_path === path && e.details?.bank_name === bank;
      if (e.event === "question_preview" && here && e.agent === "concierge") written = e.seq;
      if (e.event === "touching_up") looking = here;
      if (e.event === "touched_up" || e.event === "guide_worked") looking = false;
    }
    return { looking: looking && working, written };
  }, [events, working, bank, path]);
}
