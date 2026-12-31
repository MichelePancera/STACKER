/*
 * What the live work panel (work/LiveWork.tsx) shows, read from the sitting's events, and whether the person hid it.
 * Apart from the panel, so that the chat and a page can ask whether it is showing without drawing it.
 */
import { useMemo, useSyncExternalStore } from "react";
import type { DraftPart, EventItem, LiveThinking } from "../api";
import type { ConversationData } from "../chat/conversation";

const HIDDEN_KEY = "stack-authoring.live-work-hidden";
const listeners = new Set<() => void>();
let hidden = (() => { try { return localStorage.getItem(HIDDEN_KEY) === "1"; } catch { return false; } })();
export function setHidden(next: boolean) {
  hidden = next;
  try { localStorage.setItem(HIDDEN_KEY, next ? "1" : "0"); } catch { /* fine: this window only */ }
  listeners.forEach((l) => l());
}
export const useHidden = () => useSyncExternalStore((l) => { listeners.add(l); return () => listeners.delete(l); }, () => hidden);

export interface Card { title: string; where: string; asks: string }
export interface Work {
  title: string; since: string | null; worksAt: string | null; attempt: number; thinking: string;
  again: number;                       // how many times the Planner sent it back to the author
  cards: Card[]; parts: DraftPart[]; looked: string; tried: string[]; trying: boolean; onVariants: string; passed: number | null; testing: boolean;
  wrong: string;                       // what STACK found in the last try, while it is put right
  tries: { who: string; answers: string }[]; doubts: number; students: "" | "trying" | "tried";
  reading: boolean; judged: string[];  // the Planner's look at the question, and what it settled of the students' doubts
}

/* What this turn of work has to show; null while there is nothing of a question being written. */
export function workOf(events: EventItem[], draft: DraftPart[], live: LiveThinking | null = null): Work | null {
  let from = 0;
  events.forEach((e, i) => { if (e.kind === "waiting" && !e.waiting) from = i; });
  const work: Work = { title: "", since: null, worksAt: null, again: 0, attempt: 0, thinking: "", cards: [], parts: [], looked: "", tried: [], trying: false, onVariants: "", passed: null, testing: false,
    wrong: "", tries: [], doubts: 0, students: "", reading: false, judged: [] };
  let atWork = 0;
  for (const e of events.slice(from)) {
    const d = e.details ?? {};
    if (typeof d.of_set === "string" && d.of_set) return null;
    switch (e.event) {
      case "guide_working": if (d.card) { work.title = String(d.name || e.text || ""); work.since = e.timestamp ?? null; } break;
      case "close_by": work.cards = Array.isArray(d.cards) ? (d.cards as Card[]) : []; break;
      case "proposing": work.attempt += 1; if (work.reading) work.again += 1; work.trying = work.testing = false; work.students = ""; work.reading = false; work.since ??= e.timestamp ?? null; break;
      case "round_start": if (d.round === 1) work.attempt = 0; break;   // a build again after a review counts its own tries
      case "draft_parts": work.parts = Array.isArray(d.parts) ? (d.parts as DraftPart[]) : []; break;
      case "first_look": work.looked = e.text ?? ""; break;
      case "observing": work.trying = true; work.wrong = ""; break;
      case "answers_tried": work.trying = false; work.tried = (e.text ?? "").split("\n").slice(1).map((l) => l.trim()).filter(Boolean); break;
      case "checking": work.trying = false; work.testing = true;
        work.onVariants = Number(d.answers) ? `STACK is typing ${d.answers} answers into it, on ${Number(d.variants) === 1 ? "its one variant" : `each of ${d.variants} variants`}.` : ""; break;
      case "check_passed": work.testing = false; break;
      case "check_failed": work.trying = work.testing = false; work.wrong = (e.text ?? "").replace(/^FAILED: /, ""); break;
      case "passed_draft": work.passed = e.seq; work.worksAt ??= e.timestamp ?? null; break;
      case "trying":
        if (work.students !== "trying") { work.tries = []; work.doubts = atWork = 0; }
        work.students = "trying"; atWork += 1; break;
      case "tool_call": {
        const typed = (d.tool_input as { tries?: { answers?: Record<string, string> }[] } | undefined)?.tries;
        if (d.tool_name !== "submit_answers" || !Array.isArray(typed)) break;
        for (const one of typed) work.tries.push({ who: e.agent === "breaker" ? "Tricky student" : "Typical student",
          answers: Object.entries(one.answers ?? {}).map(([box, value]) => `${box} = ${value || "(blank)"}`).join(", ") });
        break;
      }
      case "reported": work.doubts += Number(d.findings) || 0; atWork -= 1; if (atWork <= 0) work.students = "tried"; break;
      case "draft_ready": work.reading = true; work.judged = []; break;
      case "finding_verdicts": work.judged = ((d.verdicts as { verdict: string; reason: string }[]) ?? [])
        .map((v) => `${v.verdict === "defect" ? "To put right" : "Not a fault"}: ${v.reason}`); break;
    }
  }
  if (draft.length) work.parts = draft;
  if (live && live.agent !== "question") work.thinking = live.text;
  return work.cards.length || work.parts.length || work.attempt ? work : null;
}

export function useWork(sitting: ConversationData | null): Work | null {
  const working = sitting?.state?.state === "working";
  const events = sitting?.events;
  const draft = sitting?.draft;
  const live = sitting?.live ?? null;
  return useMemo(() => (working && events ? workOf(events, draft ?? [], live) : null), [working, events, draft, live]);
}

/* What the open panel shows of this conversation: "question" once it can be tried, "work" before, "" when it is hidden or there is none. */
export function useLiveWorkShown(sitting: ConversationData | null): "" | "work" | "question" {
  const work = useWork(sitting);
  return useHidden() || !work ? "" : work.passed !== null ? "question" : "work";
}
