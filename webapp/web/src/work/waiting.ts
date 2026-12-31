/*
 * What waits for you in a bank (docs/ui_restructure.md section 2.2): the lines of the
 * Waiting box on Questions and of To do's "Waiting for you", and the In progress number in the
 * top bar. In this order:
 *   1. this tab's AI question has a plan or a review ready      -> Open it
 *   2. a batch has plans to approve or questions to review, is paused, or waits to start -> Open the batch
 *   3. your draft isn't in the bank yet                          -> See it
 *      (holding only a plan                                     -> Carry on with the AI)
 *   4. an issue assigned to you has no open draft                -> Start working on this
 *   5. your quiz draft                                           -> Finish it
 * "Yours": you opened it or you are assigned. It never shows costs.
 *
 * WHEN IT READS: lines from this computer (this tab's chat, the batch files) show at once;
 * the draft and issue lines are GitHub reads, through the same 5-second store To do uses
 * (work/workData.ts), and join when they return, so the box never holds a page up. Only a
 * page that shows the lines reads them (useWaiting). The top bar's number makes no read of
 * its own: it is the list as last read here (useWaitingCount), less this tab's own
 * conversation, which the run pill already shows.
 */
import { useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { batchApi, type AtWorkHere, type BatchBrief, type DraftHolds, type DraftItem, type RequestItem } from "../api";
import { fallbackTitle } from "../bankData";
import { isLive } from "../chat/conversation";
import { useChat } from "../chat/useChat";
import { hrefFor } from "../shell/pages";
import { useAllAdding } from "./adding";
import { useDrafts, useRequests } from "./workData";

export type WorkLineKind = "conversation" | "batch" | "draft" | "plan_draft" | "issue" | "quiz_draft";

/* One line of what waits for you: its words, the verb that takes you on (next/actions.json), where. */
export interface WorkLine {
  /* Stable, for React's keys. */
  id: string;
  kind: WorkLineKind;
  text: string;
  verb: string;
  href: string;
  /* From this computer (shown at once), not from GitHub. */
  local: boolean;
  /* This tab's own conversation (the run pill shows it; the In progress number leaves it out). */
  thisTab?: boolean;
  /* Its page on GitHub, for the small "On GitHub" link, and its number for the link's tooltip. */
  url?: string;
  number?: number;
  /* A draft holding only a plan: what "Carry on with the AI" starts the Planner on. */
  draft?: { branch: string; path: string };
  /* A draft's line: its branch, so In progress's table can say the draft waits above instead of repeating its step. */
  branch?: string;
}

// --- A draft's author and what it holds, from an older server too ----------------------------

/* Who opened the draft (the server's `author`, else GitHub's opened_by). */
export function authorOf(draft: DraftItem): string {
  return draft.author || draft.opened_by;
}

/* What the draft holds (the server's `holds`; an older server's list: questions, or nothing known). */
export function holdsOf(draft: { questions: string[]; holds?: DraftHolds[] }): DraftHolds[] {
  if (draft.holds) return draft.holds;
  return draft.questions.length ? ["questions"] : [];
}

/*
 * The file name (stem) of the quiz a quiz draft changes: the server's `quiz` (2026-10-30),
 * "" from an older server or on any other draft. It is the quiz page's own address part, so
 * "Finish it" and "Open the quiz" go straight there.
 */
export function quizOf(draft: { quiz?: string }): string {
  return draft.quiz ?? "";
}

/* A quiz draft's name: its draft is titled "Quiz: <name>" (agents/quiz.py), and every line already says it is a quiz. */
export function quizName(title: string): string {
  return title.replace(/^Quiz:\s*/, "");
}

/* Where a quiz draft opens: its quiz's page when the server named it, else the Moodle page with every quiz. */
export function quizDraftHref(bank: string, draft: { quiz?: string }): string {
  const stem = quizOf(draft);
  return stem ? hrefFor("quiz", { bank, quiz: stem }) : hrefFor("quizzes", { bank });
}

/* The question a draft holding no question yet is for, from its title ("New question: algebra/x.xml"); "" if none. */
export function draftTarget(d: DraftItem): string {
  return /^New question: (\S+\.xml)$/i.exec(d.title.trim())?.[1] ?? "";
}

/* The question a draft was a change to, when it holds nothing the bank hasn't (put back as it was): "" otherwise. */
export function sameAsBank(d: DraftItem): string {
  return d.questions.length || holdsOf(d).length ? "" : /^Question: (\S+\.xml)$/i.exec(d.title.trim())?.[1] ?? "";
}

/*
 * A question with no name yet, called by its file in words ("diagonalise_symmetric_3x3_matrix.xml"
 * -> "Diagonalise symmetric 3x3 matrix"): a new question's draft has none until it is written,
 * and its file name in snake_case is no name to show (docs/ui_restructure.md 2.6).
 */
export function nameFromFile(path: string): string {
  const words = fallbackTitle(path).replace(/[_-]+/g, " ").trim();
  return words ? words[0].toUpperCase() + words.slice(1) : "New question";
}

/* Yours: you opened it, or you are working on it. */
export function isYours(draft: DraftItem, me: string): boolean {
  return !!me && (authorOf(draft) === me || draft.assignees.includes(me) || draft.working.includes(me));
}

// --- The lines -----------------------------------------------------------------------------------

const quoted = (title: string) => `“${title}”`;

/* What a draft's conversation waits for, by its stage (agents/batch.py's); a stage not here waits for nothing. */
const WAITS_IN_ITS_CHAT: Record<string, string> = {
  review: "is ready for your review", plan_ready: "has its plan ready to build", your_reply: "has a question for you",
};

/*
 * What a running batch waits for, from its needs (agents/batch.py's lines): plans to approve, questions
 * to review, or else a look. It said "has plans to approve" whatever it waited for (2026-12-04: two
 * questions ready for review, no plan left to approve).
 */
function batchWaitsFor(needs: string[]): string {
  const plans = needs.some((n) => /for your approval/.test(n));
  const reviews = needs.some((n) => /ready for your review/.test(n));
  return plans && !reviews ? "has plans to approve" : reviews && !plans ? "has questions to review" : "needs a look";
}

function batchLines(bank: string, batches: (BatchBrief & { needs?: string[] })[]): WorkLine[] {
  const lines: WorkLine[] = [];
  for (const b of batches) {
    if (b.state !== "running" && b.state !== "draft") continue;
    const text = b.paused ? `The batch for issue #${b.issue} is paused`
      : b.state === "draft" ? `The batch for issue #${b.issue} is ready to start`
        : b.needs?.length ? `The batch for issue #${b.issue} ${batchWaitsFor(b.needs)}` : "";
    if (!text) continue;
    lines.push({ id: `batch-${b.id}`, kind: "batch", text, verb: "open_batch", local: true,
      href: hrefFor("batch", { bank, number: b.issue }) });
  }
  return lines;
}

/*
 * A line per draft of yours. Not this tab's own (its conversation line covers it), nor a going
 * batch's: the batch's line covers those, and "Carry on with the AI" on one would start a second
 * Planner on a draft the batch's Planner holds (the walk round of 2026-10-30).
 */
function draftLines(bank: string, drafts: DraftItem[], me: string, skipBranches: Set<string>,
  here: Record<string, AtWorkHere>): { questions: WorkLine[]; quizzes: WorkLine[] } {
  const questions: WorkLine[] = [];
  const quizzes: WorkLine[] = [];
  for (const d of drafts) {
    if (!isYours(d, me) || skipBranches.has(d.branch)) continue;
    const holds = holdsOf(d);
    const path = d.questions[0];
    // The question's name on the draft, else its file in words (the draft's own title is "New question: <file>").
    const name = path ? d.titles[path] || nameFromFile(path) : d.title;
    const common = { url: d.url, number: d.number, local: false, branch: d.branch };
    // A conversation on it, here: it waits for you only when it does, and its step is that conversation, not a
    // second Planner (a tester was refused "Carry on with the AI" on a draft their own chat held, 2026-12-28).
    const at = here[d.branch];
    if (at) {
      const says = WAITS_IN_ITS_CHAT[at.stage];
      if (says && !at.doing) {
        questions.push({ ...common, id: `draft-${d.branch}`, kind: "draft", verb: "open_it", text: `${quoted(name)} ${says}`,
          href: hrefFor("conversation", { bank, sitting: at.sitting }) });
      }
      continue;
    }
    if (holds.includes("quiz")) {
      quizzes.push({ ...common, id: `quiz-${d.branch}`, kind: "quiz_draft", verb: "finish_it",
        text: `Quiz ${quoted(quizName(d.title))} is a draft, not in your bank yet`, href: quizDraftHref(bank, d) });
    } else if (holds.includes("questions") && path) {
      questions.push({ ...common, id: `draft-${d.branch}`, kind: "draft", verb: "see_it",
        text: `${quoted(name)} is a draft, not in your bank yet`, href: hrefFor("question", { bank, path }, { v: "draft" }) });
    } else if (holds.length === 1 && holds[0] === "plan" && path) {
      questions.push({ ...common, id: `plan-${d.branch}`, kind: "plan_draft", verb: "carry_on_with_ai",
        text: `${quoted(name)} has only its plan so far`, href: hrefFor("question", { bank, path }, { v: "draft" }),
        draft: { branch: d.branch, path } });
    }
  }
  return { questions, quizzes };
}

/*
 * An issue of yours with no open draft. Not "not started": a question made for it may already be
 * in the bank, with the issue left open, and its drafts here are the open ones only (the walk round
 * of 2026-10-30, V14). What went in for an issue is issue #35's to know; till then the line says
 * only what is known.
 */
function issueLines(bank: string, requests: RequestItem[], me: string): WorkLine[] {
  return requests
    .filter((r) => r.state === "OPEN" && !!me && r.assignees.includes(me) && !r.drafts.length)
    .map((r) => ({ id: `issue-${r.number}`, kind: "issue" as const, verb: "start_working", local: false, url: r.url, number: r.number,
      text: `Issue #${r.number} ${quoted(r.title)} is yours, no open drafts`,
      href: hrefFor("request", { bank, number: r.number }, { start: "1" }) }));
}

// --- What the top bar's number reads: the lines as last worked out, per bank ---------------------

const lastLines = new Map<string, WorkLine[]>();
const countListeners = new Set<() => void>();
let countVersion = 0;

function keepLines(bank: string, lines: WorkLine[]) {
  const before = lastLines.get(bank);
  if (before && before.length === lines.length && before.every((l, i) => l.id === lines[i].id && l.thisTab === lines[i].thisTab)) return;
  lastLines.set(bank, lines);
  countVersion += 1;
  countListeners.forEach((told) => told());
}

/* What waited has just gone into the bank: no number until it is read again, rather than one that is wrong ("1 waiting", T08, 2026-12-31). */
export function forgetCount(bank: string) {
  if (!lastLines.delete(bank)) return;
  countVersion += 1;
  countListeners.forEach((told) => told());
}

function subscribeCount(told: () => void) {
  countListeners.add(told);
  return () => { countListeners.delete(told); };
}

/* The In progress number for `bank`: what waits for you as last read, less this tab's own conversation. null: never read here. */
export function useWaitingCount(bank: string | null): number | null {
  useSyncExternalStore(subscribeCount, () => countVersion);
  const lines = bank ? lastLines.get(bank) : undefined;
  return lines ? lines.filter((l) => !l.thisTab).length : null;
}

/*
 * The lines for `bank`, local ones at once and GitHub's when they return. `loading`: the
 * GitHub reads are still out (the box shows what it has meanwhile).
 */
export function useWaiting(bank: string): { lines: WorkLine[]; loading: boolean } {
  const chat = useChat();
  const drafts = useDrafts(bank);
  const requests = useRequests(bank);
  const [batches, setBatches] = useState<{ bank: string; list: (BatchBrief & { needs?: string[] })[]; here: Record<string, AtWorkHere> }>(
    { bank: "", list: [], here: {} });

  // The batch files are on this computer: read once per bank, and the running ones' needs with them.
  useEffect(() => {
    let live = true;
    batchApi.list(bank).then(async ({ batches: list, here = {} }) => {
      const withNeeds = await Promise.all(list.map((b) => (b.state === "running" && !b.paused
        ? batchApi.get(bank, b.issue).then((full) => ({ ...b, needs: full.needs }), () => b)
        : Promise.resolve(b))));
      if (live) setBatches({ bank, list: withNeeds, here });
    }, () => { if (live) setBatches({ bank, list: [], here: {} }); });
    return () => { live = false; };
  }, [bank]);

  // This tab's AI question: a plan ready to build, or a review waiting for you.
  const state = chat.sitting?.state ?? null;
  const sittingId = chat.sitting?.id ?? null;
  const conversation = state && isLive(state) && state.talking_to === "planner" && state.conversation.question.bank_name === bank
    ? state.conversation : null;
  const ready = conversation && (conversation.phase === "review" && state!.state === "waiting_for_user" ? "review"
    : conversation.phase === "planning" && conversation.ready_to_build ? "plan" : null);

  const ownPath = conversation?.question.relative_path ?? "";
  const ownDraft = drafts.data?.drafts.find((d) => d.branch === conversation?.question.branch_name);
  const ownName = ownPath ? ownDraft?.titles[ownPath] || nameFromFile(ownPath) : "";
  const me = drafts.data?.me || requests.data?.me || "";
  // On its way into the bank, it waits for nobody: "is a draft" stood over a line that said it was being added (T57, 2026-12-31).
  const going = useAllAdding().filter((a) => !a.problem).map((a) => a.key).join("\n");
  const lines = useMemo(() => {
    const out: WorkLine[] = [];
    if (ready && sittingId) {
      out.push({ id: `conversation-${sittingId}`, kind: "conversation", verb: "open_it", local: true, thisTab: true,
        // By its name: "Your question with the AI" said not which one, above rows that all had theirs (2026-12-28).
        text: `${ownName ? quoted(ownName) : "Your question with the AI"} ${WAITS_IN_ITS_CHAT[ready === "review" ? "review" : "plan_ready"]}`,
        branch: conversation?.question.branch_name ?? undefined, href: hrefFor("conversation", { bank, sitting: sittingId }) });
    }
    if (batches.bank === bank) out.push(...batchLines(bank, batches.list));
    const skip = new Set<string>(batches.bank === bank ? batches.list.filter((b) => b.state === "running" || b.state === "draft")
      .flatMap((b) => b.branches ?? []) : []);
    const ownBranch = conversation?.question.branch_name ?? null;
    if (ownBranch) skip.add(ownBranch);
    const onTheirWay = new Set(going.split("\n"));
    for (const d of drafts.data?.drafts ?? []) if ([d.branch, d.questions[0]].some((of) => onTheirWay.has(`draft|${bank}|${of}`) || onTheirWay.has(`edit|${bank}|${of}`))) skip.add(d.branch);
    const fromDrafts = drafts.data ? draftLines(bank, drafts.data.drafts, me, skip, batches.bank === bank ? batches.here : {}) : { questions: [], quizzes: [] };
    out.push(...fromDrafts.questions);
    if (requests.data) out.push(...issueLines(bank, requests.data.requests, me));
    out.push(...fromDrafts.quizzes);
    return out;
  }, [bank, ready, sittingId, batches, drafts.data, requests.data, me, conversation?.question.branch_name, ownName, going]);

  const loading = !(drafts.data || drafts.error) || !(requests.data || requests.error);
  useEffect(() => { if (!loading) keepLines(bank, lines); }, [bank, lines, loading]);
  return { lines, loading };
}
