/*
 * Taking things away in the background (Michele, 2026-12-03): deleting questions, discarding drafts,
 * closing or deleting issues. The button closes its dialog at once, instead of keeping it open for
 * the seconds GitHub takes, and the list shows the rows greyed with what is happening ("Deleting…",
 * "Discarding…", "Closing…") until it is done.
 *
 * Kept here, outside any page, so the work goes on when the dialog closes or the page changes
 * (deleting from a question's own page goes back to the list, where the row shows it).
 *
 * One at a time per bank: the jobs of a bank wait in line, so two changes never race on its
 * repository (each is a pull request, a branch or an issue on GitHub). A row waiting its turn is
 * greyed too.
 *
 * How a job ends:
 *   - done: the rows go (hidden at once, until the list read again no longer has them), and a toast says so;
 *   - refused or failed: the rows come back, and the list says that nothing was changed, and why;
 *   - a question delete made but not merged by GitHub: the list says the change waits In progress.
 * A note stays until the person closes it; a later job never wipes an earlier one's.
 */
import { useSyncExternalStore } from "react";
import { ApiError, bankAdminApi, workApi, type BankChangeDone } from "../api";
import { applyToRememberedList, forgetBankListing, plural } from "../bankData";
import { forgetBankWork } from "./workData";

/* What is taken away: a question (its path), a draft (its branch), an issue (its number, as text). */
export type What = "question" | "draft" | "issue";

/* A job that didn't go through, said on its list until closed. */
export interface Outcome {
  id: number;
  what: What;
  /* "Nothing was deleted: “Expand a square”." */
  title: string;
  detail: string;
  /* A question delete made, but GitHub didn't merge it: where it waits. */
  waiting?: BankChangeDone;
}

interface BankState {
  /* `${what}:${id}` -> what is happening to it, in a word ("Deleting…"). */
  busy: Map<string, string>;
  /* `${what}:${id}` -> until when it is hidden (done, while the list is read again), and what was done to it. */
  gone: Map<string, { until: number; word: string }>;
  outcomes: Outcome[];
}

type Say = (text: string, done?: boolean) => void;
/* What a job's work answers: the toast's words when it went through, or a delete GitHub left waiting. */
type Result = { said: string } | { waiting: BankChangeDone };

const GONE_FOR_MS = 120_000;   // long enough for any list to be read again without it
const EMPTY: BankState = { busy: new Map(), gone: new Map(), outcomes: [] };
const byBank = new Map<string, BankState>();
const lines = new Map<string, Promise<void>>();   // each bank's line of jobs
const listeners = new Set<() => void>();
let nextOutcome = 0;

const keyOf = (what: What, id: string) => `${what}:${id}`;

function change(bank: string, fn: (s: BankState) => BankState): void {
  byBank.set(bank, fn(byBank.get(bank) ?? EMPTY));
  listeners.forEach((told) => told());
}

/*
 * Run `work` in the bank's line, the rows `ids` greyed with `word` meanwhile. `failed`: the note's
 * title when it fails ("Nothing was deleted: …"). `after`: what to forget once GitHub has answered,
 * whatever it said. `say` is the app's toast (components/ui.tsx useToast): it lives as long as the
 * app, so it can speak after the dialog has gone.
 */
function runInBackground(job: { bank: string; what: What; ids: string[]; word: string; failed: string;
  work: () => Promise<Result>; after: () => void; say: Say }): void {
  const { bank, what, ids, word, say } = job;
  const keys = ids.map((id) => keyOf(what, id));
  change(bank, (s) => ({ ...s, busy: new Map([...s.busy, ...keys.map((k) => [k, word] as [string, string])]) }));
  const settle = (done: boolean, outcome?: Omit<Outcome, "id">) => change(bank, (s) => {
    const busy = new Map(s.busy);
    keys.forEach((k) => busy.delete(k));
    const gone = new Map(s.gone);
    if (done) keys.forEach((k) => gone.set(k, { until: Date.now() + GONE_FOR_MS, word }));
    return { busy, gone, outcomes: outcome ? [...s.outcomes, { ...outcome, id: ++nextOutcome }] : s.outcomes };
  });
  const run = () => job.work().then((r) => {
    if ("waiting" in r) {
      settle(false, { what, title: "The delete waits In progress.", detail: r.waiting.problem || "", waiting: r.waiting });
      say("The delete waits In progress: GitHub didn't merge it. The bank's list says why.");
    } else {
      settle(true);
      say(r.said, true);
    }
    job.after();
  }, (e: unknown) => {
    const detail = e instanceof ApiError ? e.detail : String(e);
    settle(false, { what, title: job.failed, detail });
    // Said wherever the person is now; the list says it too, where it happened.
    say(`${job.failed} ${detail}`);
  });
  const line = (lines.get(bank) ?? Promise.resolve()).then(run);
  lines.set(bank, line);
}

/* "“Expand a square”", or "3 questions". */
const named = (titles: string[], kind: string) => (titles.length === 1 ? `“${titles[0]}”` : plural(titles.length, kind));

/* Delete questions from the bank (one pull request, merged at once: agents/bank_admin.py). */
export function startDelete(bank: string, paths: string[], titles: string[], say: Say): void {
  runInBackground({
    bank, what: "question", ids: paths, word: "Deleting…", say,
    failed: `Nothing was deleted: ${named(titles, "question")}.`,
    work: () => bankAdminApi.apply(bank, "delete", paths, "").then((d): Result => {
      if (!d.merged) return { waiting: d };
      // Out of the remembered list first, so the rows don't come back while the bank is read again.
      applyToRememberedList(bank, "delete", paths, d.moved, "");
      return { said: paths.length === 1 ? "The question was deleted from the bank." : `${plural(paths.length, "question")} were deleted from the bank.` };
    }),
    after: () => { forgetBankWork(bank); forgetBankListing(bank); },
  });
}

/* Discard a draft: its pull request closed unmerged, its branch deleted; the bank isn't touched. */
/* `path`: only this question of a draft that holds several; the draft stays, with the others. */
export function startDiscardDraft(bank: string, branch: string, title: string, say: Say, path = ""): void {
  runInBackground({
    bank, what: "draft", ids: path ? [] : [branch], word: "Discarding…", say,
    failed: `Nothing was discarded: ${named([title], "draft")}.`,
    work: () => workApi.discardDraft(bank, branch, path).then((r): Result => ({
      said: path ? `“${title}” was left out. The others are still in the draft.` : r.left.length ? `The draft was discarded, but GitHub kept: ${r.left.join("; ")}.` : "The draft was discarded. Your bank wasn't changed.",
    })),
    // Its "Draft open" mark on the bank's list goes too.
    after: () => { forgetBankWork(bank); forgetBankListing(bank); },
  });
}

/* Close an issue, as done or not planned (reopened from the Closed list, or on GitHub). */
export function startCloseIssue(bank: string, n: number, title: string, reason: "completed" | "not planned", say: Say): void {
  runInBackground({
    bank, what: "issue", ids: [String(n)], word: "Closing…", say,
    failed: `Issue #${n} wasn't closed: “${title}”.`,
    work: () => workApi.change(bank, n, { state: "closed", reason }).then((): Result => ({
      said: `Issue #${n} closed${reason === "not planned" ? " as not planned" : " as done"}.`,
    })),
    after: () => forgetBankWork(bank),
  });
}

/* Delete an issue for good (GitHub allows only the bank's admins; the server says so in words). */
export function startDeleteIssue(bank: string, n: number, title: string, say: Say): void {
  runInBackground({
    bank, what: "issue", ids: [String(n)], word: "Deleting…", say,
    failed: `Issue #${n} wasn't deleted: “${title}”.`,
    work: () => workApi.deleteRequest(bank, n).then((): Result => ({ said: `Issue #${n} was deleted.` })),
    after: () => forgetBankWork(bank),
  });
}

/* Close a note. */
export function dismissOutcome(bank: string, id: number): void {
  change(bank, (s) => ({ ...s, outcomes: s.outcomes.filter((o) => o.id !== id) }));
}

export interface Background {
  /* What is happening to the row `id` now, in a word ("Deleting…"); "" when nothing is. */
  busyWord: (id: string) => string;
  /* The row is done with: what was done to it ("Closing…", "Deleting…"), "" when nothing was. Hidden while the list is read again. */
  goneAs: (id: string) => string;
  /* The notes of this kind's jobs that didn't go through. */
  outcomes: Outcome[];
}

/* The background jobs of `bank` on rows of kind `what`; redrawn when any changes. */
export function useBackground(bank: string, what: What): Background {
  const state = useSyncExternalStore(
    (told) => { listeners.add(told); return () => { listeners.delete(told); }; },
    () => byBank.get(bank) ?? EMPTY,
  );
  return {
    busyWord: (id) => state.busy.get(keyOf(what, id)) ?? "",
    goneAs: (id) => {
      const gone = state.gone.get(keyOf(what, id));
      return gone && gone.until > Date.now() ? gone.word : "";
    },
    outcomes: state.outcomes.filter((o) => o.what === what),
  };
}
