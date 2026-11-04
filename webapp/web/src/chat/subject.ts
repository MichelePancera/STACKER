/*
 * What the tab's conversation is about, and whether the page on screen is about something else
 * (polish A3, 2026-10-30). The walk found the dock beside + New question showing a Planner's
 * conversation about another question, "Stopped by you", under a head that said Concierge and a
 * Sees line naming the new page: three things that didn't agree. And "Tell the chat what you
 * need" on an empty bank put the cursor in another bank's Planner reply box (walk finding V12).
 *
 * The rule (one conversation per tab stays the rule for live work, Michele's chat rule):
 *   - a conversation that has ENDED (stopped, done, discarded, crashed) doesn't follow you onto a
 *     page about something else: the dock starts fresh there (chat/ChatProvider.tsx), and the
 *     ended one stays in Past conversations, nothing deleted;
 *   - one still running or waiting for you follows you, and the dock's head says what it is
 *     about (chat/ChatDock.tsx), so it is never taken for the page beside it.
 * "Something else": a new question; another bank; another question (its page, its editor, its
 * plan, or the AI page of a sitting this conversation doesn't hold).
 */
import type { EventItem, SittingState } from "../api";
import { pageAt } from "../shell/pages";

export interface Subject {
  /* Its bank: its question's, else the bank its last message was sent from; null when not known. */
  bank: string | null;
  /* The question its newest sitting works on (a Planner's); null for a chat with the Concierge or the orchestrator. */
  path: string | null;
  /* Its sittings: the AI page of one of them is its own page. */
  sittings: string[];
}

export const NO_SUBJECT: Subject = { bank: null, path: null, sittings: [] };

/*
 * What a conversation is about, from its newest sitting: the live sitting's own state when it is
 * that one (it names the question from its first record), else the question its Planner took in
 * the transcript (the first preview it showed, as the chat's "Writing … with the Planner" line).
 * `saidFrom`: the bank the person's last message was sent from, for a chat with no question.
 */
export function subjectOf(sittings: string[], transcript: { sitting: string; events: EventItem[] }[],
  state: SittingState | null, saidFrom: string | null): Subject {
  const newest = sittings[sittings.length - 1] ?? transcript[transcript.length - 1]?.sitting ?? null;
  if (!newest) return { ...NO_SUBJECT, bank: saidFrom };
  const question = state && state.id === newest ? state.conversation.question : null;
  if (question?.relative_path) return { bank: question.bank_name || saidFrom, path: question.relative_path, sittings };
  let bank: string | null = null;
  for (const e of transcript.find((g) => g.sitting === newest)?.events ?? []) {
    const d = e.details ?? {};
    if (typeof d.bank_name === "string" && d.bank_name) bank = d.bank_name;
    if (e.event === "question_preview" && e.agent === "planner" && typeof d.relative_path === "string" && d.relative_path) {
      return { bank: bank || saidFrom, path: d.relative_path, sittings };
    }
  }
  return { bank: saidFrom, path: null, sittings };
}

/* Whether the page at this address is about something other than `subject` (the rule above). */
export function aboutSomethingElse(pathname: string, search: string, subject: Subject): boolean {
  const at = pageAt(pathname, search);
  if (!at) return false;
  const id = at.page.id;
  if (id === "new_question" || id === "blank_question") return true;
  const bank = at.params.bank;
  if (bank && subject.bank && bank !== subject.bank) return true;
  if (id === "conversation") return !subject.sittings.includes(at.params.sitting);
  const path = at.params.path;
  return !!(path && subject.path && path !== subject.path);
}
