/*
 * What the batch's page (pages/BatchPage.tsx) and the switcher on its questions' pages (work/BatchSwitcher.tsx)
 * both say about a batch: a stage's colour, and how far it has come.
 */
import type { BatchQuestionView, BatchStage } from "../api";
import type { Tone } from "../components/ui";

export const STAGE_TONE: Record<BatchStage, Tone> = {
  waiting: "", queued: "", problem: "danger", planning: "accent", your_reply: "warning", plan_ready: "warning", approved: "accent",
  building: "accent", review: "warning", added: "success", kept: "draft", abandoned: "danger", stopped: "danger",
  crashed: "danger", interrupted: "danger",
};

/* A title as people write it: "x^2 + bx" with its power raised. Only plain numbers are, so nothing is misread. */
export function titleWords(title: string): string {
  return title.replace(/\^\{?(\d+)\}?/g, (_, digits: string) => [...digits].map((d) => "⁰¹²³⁴⁵⁶⁷⁸⁹"[Number(d)]).join(""));
}

/* Whose turn a question is: in the bank, yours, being made, stopped, or not started. */
export type Turn = "bank" | "yours" | "making" | "stopped" | "waiting";

export function turnOf(q: BatchQuestionView): Turn {
  if (q.stage === "added") return "bank";
  // Kept (a restart found it finished, or its Planner was closed at the review): the draft is yours to add.
  if (q.asks || q.can_approve || q.stage === "kept" || (q.stage === "review" && !q.doing && !q.adding)) return "yours";
  if (["problem", "abandoned", "stopped", "crashed", "interrupted"].includes(q.stage)) return "stopped";
  return q.stage === "waiting" || q.stage === "queued" ? "waiting" : "making";
}

const TURN_WORDS: [Turn, string][] = [["bank", "in your bank"], ["yours", "waiting for you"], ["making", "being made"],
  ["waiting", "not started"], ["stopped", "stopped"]];

/* "1 in your bank, 2 being made", and each question's part of the bar in that order. */
export function batchProgress(questions: BatchQuestionView[]): { words: string; share: Turn[] } {
  const turns = questions.map(turnOf);
  const words = TURN_WORDS.map(([turn, said]) => [turns.filter((t) => t === turn).length, said] as const)
    .filter(([n]) => n).map(([n, said]) => `${n} ${said}`).join(", ");
  return { words, share: TURN_WORDS.flatMap(([turn]) => turns.filter((t) => t === turn)) };
}
