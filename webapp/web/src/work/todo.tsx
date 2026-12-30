/*
 * What the In progress and Issues pages share (docs/ui_restructure.md 8.8): In progress, Issues, an issue and a
 * batch. These are the pieces under
 * them:
 *   - TodoHead: the page's name, the bank it is in, when its list was read (and the button
 *     that reads it again), and the page's own next steps;
 *   - useBankBatches: the bank's batches, read from this computer's batch files (no GitHub
 *     call), so a row or an issue can say "Open the batch" without asking for one that isn't
 *     there (a 404 the browser would log as an error);
 *   - useRunAsBatch: Run as a batch in one click, from an issue's row or its page (the batch
 *     is made, which only reads the issue from GitHub, then its page opens on "Start with N
 *     questions");
 *   - draftConfirm: what Add to bank says before it adds a draft (the issue it closes, who
 *     else is on it), so the one confirm rule of work/AddToBank.tsx has its facts;
 *   - newQuizHref: "Make a quiz from these", with the questions ticked in the new quiz;
 *   - IssueQuestions: the slot for the questions an issue names (#35, not built yet).
 */
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { Link, useNavigate } from "react-router";
import { ApiError, batchApi, type AtWorkHere, type BatchBrief, type DraftItem } from "../api";
import { hrefFor, pageById } from "../shell/pages";
import { Freshness } from "../components/Freshness";
import { useOnThisComputer } from "../settings/parts";
import { forgetBankWork, type Loaded } from "./workData";

/* An In progress or Issues page's head: its name (the top bar says it too, but the page reads on its own), the bank, its next steps. */
export function TodoHead({ page, bank, list, children }:
  { page: "drafts" | "requests"; bank: string; list?: Loaded<unknown>; children?: ReactNode }) {
  const here = useOnThisComputer(bank);
  return (
    <div className="page-head todo-head">
      <div className="page-head__title">
        <h1 className="t-h1">{pageById(page).label}</h1>
        {/* Issues are the bank's GitHub issues, said where the page is named (Michele, 2026-11-01: the blind team never read the footnote). */}
        <p className="muted small row-s">
          <span>In {bank}{page === "requests" && !here ? " · from GitHub" : ""}</span>
          {/* The list shows at once (remembered) and is read again in the background; the button asks now (Michele, 2026-11-09). */}
          {list?.data ? <Freshness at={list.readAt} refreshing={list.refreshing} failed={list.refreshFailed?.detail}
            onRefresh={() => forgetBankWork(bank)} label="Refresh" title={here ? "When this list was read" : "When this list was read from GitHub"} /> : null}
        </p>
      </div>
      {children}
    </div>
  );
}

/* A batch still going: being agreed, or running (paused too). Done, ended and abandoned ones are in their issue. */
export const GOING = new Set<BatchBrief["state"]>(["draft", "running"]);

/* The bank's batches, read once per bank when the page opens; null until read (or when they can't be read). */
export function useBankBatches(bank: string): BatchBrief[] | null {
  return useBankWorkHere(bank).batches;
}

/*
 * The batches, and the drafts with a conversation on this computer (`here`, by branch): from the server's
 * memory and its batch files, no GitHub call, so In progress reads them again every `everyMs`.
 */
export function useBankWorkHere(bank: string, everyMs = 0): WorkHere {
  const [listed, setListed] = useState<WorkHere & { bank: string }>({ bank: "", ...NOTHING_HERE });
  useEffect(() => {
    let live = true;
    const read = () => batchApi.list(bank).then((r) => { if (live) setListed({ bank, batches: r.batches, here: r.here ?? {}, changing: r.changing ?? [] }); },
      // No list: no batch lines, the rest still shows. One that was read stays through a failed read.
      () => { if (live) setListed((was) => (was.bank === bank ? was : { bank, ...NOTHING_HERE })); });
    read();
    const timer = everyMs ? window.setInterval(read, everyMs) : 0;
    return () => { live = false; window.clearInterval(timer); };
  }, [bank, everyMs]);
  return listed.bank === bank ? listed : NOTHING_HERE;
}

/* `changing`: the drafts the Guide is changing now, by branch. */
interface WorkHere { batches: BatchBrief[] | null; here: Record<string, AtWorkHere>; changing: string[] }
const NOTHING_HERE: WorkHere = { batches: null, here: {}, changing: [] };

/* The going batch (being agreed or running) a draft belongs to, by its branch; else undefined. */
export function batchOfDraft(batches: BatchBrief[] | null, branch: string): BatchBrief | undefined {
  return batches?.find((b) => GOING.has(b.state) && (b.branches ?? []).includes(branch));
}

/* The batch of issue `number`, when one is going (being agreed or running); else undefined. */
export function goingBatchOf(batches: BatchBrief[] | null, number: number): BatchBrief | undefined {
  return batches?.find((b) => b.issue === number && GOING.has(b.state));
}

/* An issue's open sub-issues (a batch takes those): two or more make Run as a batch the way to start it. */
export function openSubIssues(issue: { sub_total: number; sub_done: number }): number {
  return Math.max(0, issue.sub_total - issue.sub_done);
}

/*
 * Run as a batch, in one click: the batch is made (it only reads the issue and its
 * sub-issues from GitHub; nothing is written there until "Start with N questions"), then its
 * page opens. One already going for the issue is the one opened. `busy`: the issue being made
 * into a batch; `problem`: the server's refusal, in its words.
 */
export function useRunAsBatch(bank: string) {
  const navigate = useNavigate();
  const [busy, setBusy] = useState<number | null>(null);
  const [problem, setProblem] = useState<{ number: number; text: string } | null>(null);
  const run = useCallback((number: number) => {
    setBusy(number);
    setProblem(null);
    batchApi.make(bank, number).then(
      () => { forgetBankWork(bank); navigate(hrefFor("batch", { bank, number })); },
      (e) => { setProblem({ number, text: e instanceof ApiError ? e.detail : String(e) }); setBusy(null); },
    );
  }, [bank, navigate]);
  return { run, busy, problem };
}

/* The open draft that holds `path`: the one on `branch` when it is named, else the first. */
export function findDraft(drafts: DraftItem[], path: string, branch: string | null): DraftItem | null {
  const on = drafts.filter((d) => d.questions.includes(path));
  return (branch ? on.find((d) => d.branch === branch) : undefined) ?? on[0] ?? null;
}

/* What Add to bank says before it adds a draft: the issues it closes, and who else is working on it. */
export function draftConfirm(draft: { requests?: { number: number; closes: boolean }[]; working: string[] }, me: string):
  { closes: number[]; others: string[] } {
  return {
    closes: (draft.requests ?? []).filter((r) => r.closes).map((r) => r.number),
    others: draft.working.filter((login) => login && login !== me),
  };
}

/*
 * "Make a quiz from these": the new quiz with these questions already in it (the quiz
 * editor reads ?questions=, the paths joined by commas; docs/ui_restructure.md 8.5 and 8.9).
 */
export function newQuizHref(bank: string, paths: string[]): string {
  return hrefFor("new_quiz", { bank }, { questions: paths.length ? paths.join(",") : undefined });
}

/*
 * The questions an issue names (issue #35, "an issue names its questions"; docs/ui_restructure.md
 * 6.5: "slot left"). Not built yet: an issue names no question today, so the issue's page
 * shows no such list and the Start dialog preselects none. When #35 lands, `issueQuestions`
 * reads them, IssueQuestions lists them on the issue's page (and New issue gains its picker,
 * work/dialogs.tsx), and Start working preselects the one.
 */
export function issueQuestions(_issue: { number: number; body?: string }): string[] {
  return [];
}

export function IssueQuestions({ bank, paths, titleOf }: { bank: string; paths: string[]; titleOf: (path: string) => string }) {
  if (!paths.length) return null;
  return (
    <section className="stack-s" aria-labelledby="named-questions">
      <h2 className="t-h3" id="named-questions">Its questions</h2>
      <ul className="plain-list">
        {paths.map((p) => <li key={p}><Link to={hrefFor("question", { bank, path: p })}>{titleOf(p)}</Link></li>)}
      </ul>
    </section>
  );
}
