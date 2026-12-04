/*
 * A request run as a batch (agents/batch.py; session 5 of docs/batch_work_plan.md; issue #15):
 * one Planner for each of its questions, all followed here.
 *
 *   /banks/<bank>/requests/<n>/batch
 *
 * What it shows, all read from the server's code, never from an agent's memory: each question's
 * stage, how long it has been there, what its Planner is doing right now, and a way into its
 * Planner conversation; what waits for the person. No costs and no spending cap (Michele,
 * 2026-10-23 and 2026-11-01). What it does: start the batch (the person's yes to its sub-issues
 * and drafts), approve plans (ticked ones, or all: plans only, never adding to the bank, which
 * stays in each question's own conversation), resume after a restart, hand a Planner back to the
 * orchestrator, send the Coordinator's suggested changes to the Planners. The chat
 * beside it is the tab's chat while it is this batch's orchestrator; another conversation (a
 * question's Planner waiting at its review) stays in the shell's dock, where Chat hides it (the
 * walk round of 2026-10-30: its review card sat here under the orchestrator's title).
 *
 * Every state is drawn: no batch yet, not started (the list to agree), running, paused by a
 * restart, the first build held, done, ended with questions not in the bank.
 * Its next steps (next/batch.json; docs/ui_restructure.md 4.2, 8.8): one filled button per
 * state, on the page while it is agreed, runs or is paused (Start with N questions, Approve
 * all plans, Resume); a Next bar once it ends: done, Download all for Moodle
 * and Make a quiz from these.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router";
import { ApiError, api, batchApi, type BatchQuestionView, type BatchStage, type BatchView, type MaterialItem } from "../api";
import { useBankQuestions } from "../bankData";
import { NextSteps } from "../components/NextSteps";
import { verbLabel } from "../components/nextActions";
import { BackLink, Badge, Button, Dialog, EmptyState, ErrorCard, Icon, SkeletonRows, useToast, type Tone } from "../components/ui";
import { MoodleDownload } from "../moodle/MoodleDownload";
import { useChat, useScreen } from "../chat/useChat";
import { AddToBank } from "../work/AddToBank";
import { useCarryOnWithAI } from "../work/carryOn";
import { newQuizHref } from "../work/todo";
import { forgetBankWork, requestHref } from "../work/workData";
import { HostedChat } from "./ConversationPage";
import { APP_NAME } from "../shell/appName";

// How often the page reads the batch again while it runs: often enough that each row's "now" line
// follows its Planner step by step (Michele, 2026-10-23: "live updates, pretty frequent").
const POLL_MS = 2000;

const STAGE_TONE: Record<BatchStage, Tone> = {
  waiting: "", queued: "", problem: "danger", planning: "accent", your_reply: "warning", plan_ready: "warning", approved: "accent",
  building: "accent", review: "warning", added: "success", kept: "draft", abandoned: "danger", stopped: "danger",
  crashed: "danger", interrupted: "danger",
};

/*
 * Why new questions can't go in this category, or "" (the rule each question's path follows on the
 * server, agents/new_question.py save_path_for: each folder letters, numbers, spaces, _ and -, no space at
 * either end; spaces since 2026-12-04, Michele). Said under
 * the box before Start, so a batch never starts with a category every question would fail on (the
 * walk round of 2026-10-30: "linear algebra" ended the batch at once, with nothing made).
 */
function categoryProblem(category: string): string {
  // Each part is trimmed first, as the server does ("algebra / linear" is "algebra/linear").
  const bad = category.split("/").map((part) => part.trim()).filter(Boolean).find((part) => !/^[\p{L}\p{N}_\- ]+$/u.test(part));
  if (!bad) return "";
  const better = bad.replace(/[^\p{L}\p{N}_\- ]+/gu, " ").replace(/\s+/g, " ").trim() || "linear algebra";
  return `“${bad}” can't be a category name: use letters, numbers, spaces, _ and - (for example ${better}).`;
}

/* How long ago a step was logged, by the server's clock: "just now", "40 s ago", "3 min ago". */
function agoWords(at: string, serverTime: string): string {
  const seconds = Math.max(0, Math.round((new Date(serverTime).getTime() - new Date(at).getTime()) / 1000));
  if (!at || Number.isNaN(seconds)) return "";
  if (seconds < 5) return "just now";
  if (seconds < 60) return `${seconds} s ago`;
  return `${Math.round(seconds / 60)} min ago`;
}

/* How long the question has been in its stage, by the server's clock: "for 4 min". */
function forHowLong(since: string, serverTime: string): string {
  if (!since) return "";
  const minutes = Math.max(0, Math.round((new Date(serverTime).getTime() - new Date(since).getTime()) / 60_000));
  if (Number.isNaN(minutes)) return "";
  if (minutes < 1) return "just now";
  if (minutes < 60) return `for ${minutes} min`;
  const hours = Math.floor(minutes / 60);
  return `for ${hours} h ${minutes % 60} min`;
}

export function BatchPage() {
  const params = useParams();
  const bank = params.bank ?? "";
  const number = Number(params.number);
  const toast = useToast();
  const chat = useChat();
  const [batch, setBatch] = useState<BatchView | null>(null);
  const [none, setNone] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [ticked, setTicked] = useState<number[]>([]);
  const [category, setCategory] = useState("");
  // The bank's categories, offered in the "Where new questions go" box.
  const { listing } = useBankQuestions(bank);
  const categories = useMemo(() => [...new Set((listing?.questions ?? []).map((q) => q.category).filter(Boolean))].sort(), [listing]);

  // Which issue's batch is on screen, for read below (a ref: it changes no drawing).
  const shownFor = useRef("");
  useEffect(() => { shownFor.current = batch ? `${batch.bank_name}\n${batch.issue}` : ""; }, [batch]);
  const read = useCallback(() => {
    const get = () => batchApi.get(bank, number).then((b) => { setBatch(b); setNone(false); setError(null); },
      (e: ApiError) => { if (e.status === 404) { setNone(true); setBatch(null); } else setError(e); });
    // While a batch is shown (the reads every few seconds), it is asked for straight away. Before, the
    // bank's list first (this computer's batch files, no GitHub): an issue with no batch is said so
    // without asking for it, since the 404 that answers shows in the browser as an error.
    if (shownFor.current === `${bank}\n${number}`) { get(); return; }
    batchApi.list(bank).then((r) => {
      if (r.batches.some((b) => b.issue === number)) get();
      else { setNone(true); setBatch(null); setError(null); }
    }, get);
  }, [bank, number]);
  useEffect(() => { read(); }, [read]);
  // Read again every few seconds while it moves: running, being agreed, or abandoned with GitHub still to do.
  const live = batch?.state === "running" || batch?.state === "draft" || !!batch?.discard_pending;
  useEffect(() => {
    if (!live) return;
    const timer = window.setInterval(read, POLL_MS);
    return () => window.clearInterval(timer);
  }, [live, read]);
  useEffect(() => { document.title = `Batch · ${batch?.title ?? `Issue #${number}`} · ${APP_NAME}`; }, [batch?.title, number]);
  useScreen({ page: "batch", bank_name: bank, request_number: number, title: batch?.title });

  // A tick kept only while it can still be approved.
  const ready = useMemo(() => (batch?.questions ?? []).filter((q) => q.can_approve).map((q) => q.position), [batch]);
  // The cross-check's suggestions that can go to their Planners now (issue #45).
  const sendable = (batch?.questions ?? []).filter((q) => q.suggested && !q.suggestion_sent_at && !q.why_not_send).length;
  const chosen = ticked.filter((p) => ready.includes(p));
  // Each ready plan as this page shows it: an approval holds only for that version, so a plan saved
  // after the page last read the batch is named back, never approved unseen.
  const versions = useMemo(() => Object.fromEntries((batch?.questions ?? []).filter((q) => q.can_approve)
    .map((q) => [q.position, q.plan_version])), [batch]);
  const approvePlans = (what: string, positions: number[] | "all") => {
    setBusy(what);
    setProblem(null);
    batchApi.approve(bank, number, positions, versions).then((b) => {
      setBatch(b);
      setNone(false);
      if (b.approved.length) toast(`Approved ${b.approved.length}.`, true);
      if (b.changed.length) {
        setProblem(`${b.changed.map((p) => `Q${p}`).join(", ")}: the plan changed since this page showed it, so it `
          + "wasn't approved. Look at it again, then approve it.");
      } else if (!b.approved.length) setProblem("Nothing was approved: no plan is ready now.");
    }, (e: ApiError) => setProblem(e.detail)).finally(() => setBusy(""));
  };

  /* One action on the batch: busy while it runs, the batch as the server answers, a refusal in words.
     Answers whether it went through, for a caller that keeps something open until it has (the plan's editor). */
  const act = (what: string, run: () => Promise<BatchView>, done?: string): Promise<boolean> => {
    setBusy(what);
    setProblem(null);
    return run().then((b) => { setBatch(b); setNone(false); if (done) toast(done, true); return true; },
      (e: ApiError) => { setProblem(e.detail); return false; }).finally(() => setBusy(""));
  };

  // The tab's chat is this batch's orchestrator: only then is it drawn in this page's column.
  const chatBatch = chat.sitting?.state?.conversation.batch;
  const ownChat = chat.sitting?.state?.talking_to === "orchestrator" && chatBatch?.bank_name === bank && chatBatch?.number === number;
  const talkingHere = ownChat && ["working", "waiting_for_user"].includes(chat.sitting?.state?.state ?? "");
  const talk = () => {
    setBusy("talk");
    setProblem(null);
    chat.ensure().then((id) => batchApi.talk(bank, number, id)).then((st) => chat.adopt(st.id),
      (e: ApiError) => setProblem(e.detail)).finally(() => setBusy(""));
  };

  const head = (
    <BackLink to={requestHref(bank, number)} label={`Issue #${number}`} />
  );

  let main;
  if (error) {
    main = (
      <>
        {head}
        <ErrorCard title="We couldn't read this batch." safe="Nothing was changed." actions={<Button onClick={read}>Try again</Button>}
          details={`${error.status || "no answer"}: ${error.detail}`} />
      </>
    );
  } else if (none) {
    main = (
      <>
        {head}
        <h1 className="t-h1">Batch</h1>
        <NextSteps page="batch" state="none" vars={{ number }} params={{ bank, number }}
          on={{ run_as_batch: () => { if (!busy) act("make", () => batchApi.make(bank, number).then((b) => { forgetBankWork(bank); return b; })); } }} />
        {busy === "make" ? <p className="row-s muted small" role="status"><span className="spinner" aria-hidden="true" />Reading the issue and its sub-issues…</p> : null}
        {problem ? <ErrorCard title="It couldn't be made." safe={problem} /> : null}
      </>
    );
  } else if (!batch) {
    main = <>{head}<h1 className="t-h1">Batch</h1><SkeletonRows n={4} /></>;
  } else {
    const categoryWrong = batch.state === "draft" ? categoryProblem(category || batch.category) : "";
    // A batch with a plan starts once the plan is approved as it is (agents/batch.py's start).
    const planWaits = !!batch.batch_plan?.version && !batch.batch_plan.approved;
    main = (
      <>
        {head}
        <BatchHead batch={batch} />
        <BatchEnding bank={bank} batch={batch} />
        <Needs batch={batch} busy={busy}
          onResume={() => act("resume", () => batchApi.resume(bank, number), "Resumed: the Planners start again on their drafts.")}
          onRelease={() => act("release", () => batchApi.release(bank, number), "The other approved plans build now.")} />
        {batch.scheduler_problem?.text ? (
          <div className="flag-strip" role="alert">
            <Icon name="alert" /><span><b>The batch's scheduler hit a problem</b>
              {batch.scheduler_problem.at ? ` at ${batch.scheduler_problem.at.slice(11, 16)}` : ""}: {batch.scheduler_problem.text.replace(/\.$/, "")}.
              It tries again every few seconds; nothing already made is lost.</span>
          </div>
        ) : null}
        {batch.cross_check?.text ? (
          <div className="flag-strip flag-strip--quiet" role="status">
            <Icon name={batch.cross_check.state === "done" ? "check" : "info"} /><span>{batch.cross_check.text}</span>
          </div>
        ) : null}
        {problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}

        <BatchPlan bank={bank} batch={batch} busy={busy}
          onSave={(text, version) => act("plan-save", () => batchApi.savePlan(bank, number, text, version), "The batch plan is saved.")}
          onApprove={(version) => act("plan-approve", () => batchApi.approvePlan(bank, number, version), "The batch plan is approved.")}
          onSources={(names) => act("sources", () => batchApi.setSources(bank, number, names), "The batch's documents are set.")} />

        {batch.state === "draft" ? (
          <section className="card card--pad-l stack" aria-labelledby="start-h">
            <h2 className="t-h3" id="start-h">Start the batch</h2>
            <p className="hint prose">Starting it makes a sub-issue for each question that has none, then a draft and a
              Planner for each, at most {batch.max_runs} at once. Agree the list first, here or with the Coordinator.</p>
            <div className="field" style={{ maxWidth: 420 }}>
              <label className="label" htmlFor="batch-category">Where new questions go <span className="muted small">(a category of the bank)</span></label>
              <input id="batch-category" className="input" value={category} placeholder={batch.category || "e.g. linear-algebra/eigenvalues"}
                list="batch-categories" aria-invalid={categoryWrong ? true : undefined}
                aria-describedby={categoryWrong ? "batch-category-error" : undefined}
                onChange={(e) => setCategory(e.target.value)} />
              <datalist id="batch-categories">{categories.map((c) => <option key={c} value={c} />)}</datalist>
              {categoryWrong ? <p className="field-error" id="batch-category-error"><Icon name="alert" /><span>{categoryWrong}</span></p> : null}
            </div>
            <div>
              <Button kind="primary" icon="send" loading={busy === "start"} loadingLabel="Starting…"
                disabled={!batch.questions.length || !!categoryWrong || planWaits}
                reason={!batch.questions.length ? "Add sub-issues to the issue first, or ask the Coordinator to propose them."
                  : categoryWrong ? "Fix where new questions go first"
                    : planWaits ? "Approve the batch plan first" : undefined}
                onClick={() => act("start", () => batchApi.start(bank, number, category || batch.category),
                  "Started: the drafts and Planners start in a moment.")}>
                Start with {batch.questions.length} question{batch.questions.length === 1 ? "" : "s"}</Button>
            </div>
          </section>
        ) : null}

        <section className="stack-s" aria-labelledby="questions-h">
          <div className="spread">
            <h2 className="t-h3" id="questions-h">Questions</h2>
            {batch.state === "running" ? (
              <div className="btn-group">
                {sendable > 1 ? (
                  <Button size="sm" kind="secondary" loading={busy === "send-all"} loadingLabel="Sending…"
                    onClick={() => act("send-all", () => batchApi.sendSuggestions(bank, number),
                      "Sent: each Planner builds its question again with the changes.")}>
                    Send all suggestions ({sendable})</Button>
                ) : null}
                <Button size="sm" disabled={!chosen.length} loading={busy === "approve"} loadingLabel="Approving…"
                  onClick={() => approvePlans("approve", chosen)}>
                  Approve selected{chosen.length ? ` (${chosen.length})` : ""}</Button>
                <Button size="sm" kind={batch.paused || batch.trial_held ? "secondary" : "primary"} disabled={!ready.length}
                  loading={busy === "all"} loadingLabel="Approving…" onClick={() => approvePlans("all", "all")}>
                  Approve all plans{ready.length ? ` (${ready.length})` : ""}</Button>
              </div>
            ) : null}
          </div>
          {batch.state === "running" ? (
            <p className="hint">Approving a plan starts its build; the first one builds alone, then the rest. Adding a
              question to your bank stays in its own conversation, after its review.</p>
          ) : null}
          {batch.questions.length ? (
            <div className="table-wrap">
              <table className="dtable batch-table">
                <caption className="sr-only">The batch's questions</caption>
                <thead>
                  <tr>
                    <th scope="col"><span className="sr-only">Select</span></th>
                    <th scope="col">Question</th><th scope="col">Stage</th>
                    <th scope="col"><span className="sr-only">Open</span></th>
                  </tr>
                </thead>
                <tbody>
                  {batch.questions.map((q) => (
                    <QuestionRow key={q.position} bank={bank} number={number} q={q} serverTime={batch.server_time}
                      ticked={ticked.includes(q.position)} busy={busy}
                      onTick={(on) => setTicked((t) => (on ? [...t, q.position] : t.filter((p) => p !== q.position)))}
                      onHandBack={() => act(`back${q.position}`, () => batchApi.handBack(bank, number, q.position),
                        "Handed back to the Coordinator.")}
                      onStopWaiting={() => act(`wait${q.position}`, () => batchApi.stopWaiting(bank, number, q.position),
                        "It starts now, without waiting.")}
                      onSend={() => act(`send${q.position}`, () => batchApi.sendSuggestions(bank, number, [q.position]),
                        "Sent: its Planner builds it again with these changes.")}
                      onAdded={(b) => { setBatch(b); setNone(false); }} />
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <EmptyState title="No questions yet."
              text="The questions are the issue's sub-issues. Add them on the issue's page, or ask the Coordinator to propose a list." />
          )}
        </section>

        <section className="card stack-s" aria-labelledby="orch-h">
          <h2 className="t-h3" id="orch-h">The Coordinator</h2>
          {!batch.orchestrator_on ? (
            <p className="muted small">The Coordinator is switched off (its box on the Assistants page): this page runs the batch by hand.</p>
          ) : talkingHere ? (
            <p className="muted small">It is in the chat beside this list: ask how it is going, what is slow, what is ready, or what to change.</p>
          ) : (
            <>
              <p className="muted small">It agrees the list and the batch plan with you, steers the Planners and answers
                “how is it going” from this page's numbers. It presses a question's Build it when you ask, or when its plan fits the batch plan.</p>
              <div><Button icon="chat" loading={busy === "talk"} loadingLabel="Opening…" onClick={talk}>Talk to the Coordinator</Button></div>
            </>
          )}
          {batch.orchestrator_on ? (
            <Coordination batch={batch} busy={busy === "coordination"}
              onSwitch={(on) => act("coordination", () => batchApi.setCoordination(bank, number, on),
                on ? "The Coordinator checks the plans again." : "The Coordinator's own changes are off.")} />
          ) : null}
        </section>

        <Abandon batch={batch} busy={busy === "abandon"}
          onAbandon={(drafts, issues) => act("abandon", () => batchApi.abandon(bank, number, drafts, issues),
            "Abandoned: the Planners are stopping.")} />
      </>
    );
  }

  // The tab's chat in this page's column, once it is known (drawn in the same first commit as
  // the shell's own dock, the shell would take it and then park it out of sight, found
  // 2026-10-22), and only while it is this batch's orchestrator.
  const hosting = chat.ready && ownChat;
  return (
    <div className="page">
      <div className={hosting || !chat.ready ? "qpage qpage--conv" : "qpage qpage--single"}>
        <div className="qmain stack-l">{main}</div>
        {hosting ? <HostedChat title="Chat · the Coordinator" />
          : !chat.ready ? <p className="muted small" role="status"><span className="spinner" aria-hidden="true" />Connecting…</p> : null}
      </div>
    </div>
  );
}

/*
 * Abandon the batch (Michele, 2026-10-23: "abandon this run, delete the branches"; the
 * orchestrator's abandon_batch does the same). Every Planner stops; the drafts and the issues
 * go only if ticked. Once abandoned, it is offered again only to try what was left.
 */
function Abandon({ batch, busy, onAbandon }: { batch: BatchView; busy: boolean; onAbandon: (drafts: boolean, issues: boolean) => void }) {
  const [open, setOpen] = useState(false);
  const [drafts, setDrafts] = useState(true);
  const [issues, setIssues] = useState(false);
  const left = batch.questions.some((q) => q.problem) && !batch.discard_pending;
  if (batch.state === "done" || (batch.state === "discarded" && !left)) return null;
  const notInBank = batch.questions.filter((q) => q.stage !== "added").length;
  const dialog = open ? (
        <Dialog title="Abandon this batch?" onClose={() => setOpen(false)} blocking={busy} alert
          foot={<>
            <Button kind="quiet" onClick={() => setOpen(false)} disabled={busy}>Cancel</Button>
            <Button kind="danger" loading={busy} loadingLabel="Abandoning…"
              onClick={() => { onAbandon(drafts, issues); setOpen(false); }}>Abandon</Button>
          </>}>
          <div className="stack">
            <p>Every Planner stops after the step it is in. {notInBank} question{notInBank === 1 ? "" : "s"} not in the bank.</p>
            <label className="check">
              <input type="checkbox" checked={drafts} onChange={(e) => setDrafts(e.target.checked)} />
              <span>Delete their drafts</span>
            </label>
            <label className="check">
              <input type="checkbox" checked={issues} onChange={(e) => setIssues(e.target.checked)} />
              <span>Close the sub-issues and issue #{batch.issue} as not planned</span>
            </label>
            <p className="muted small">These changes are made on GitHub, for everyone. A deleted draft can still be brought back there.</p>
          </div>
        </Dialog>
  ) : null;
  // Something left on GitHub is a problem to see; abandoning is a rare act, folded under More (docs/ui_restructure.md 5).
  if (left) {
    return (
      <section className="card stack-s" aria-labelledby="abandon-h">
        <h2 className="t-h3" id="abandon-h">Something was left on GitHub</h2>
        <p className="muted small">Try again what couldn't be done: each row says what was left.</p>
        <div><Button size="sm" icon="refresh" onClick={() => setOpen(true)}>Try again</Button></div>
        {dialog}
      </section>
    );
  }
  return (
    <details className="more-section">
      <summary>More</summary>
      <div className="stack-s">
        <p className="muted small">Abandon the batch: every Planner stops. A question already in the bank stays there.</p>
        <div><Button kind="quiet" size="sm" icon="stop" onClick={() => setOpen(true)}>Abandon the batch…</Button></div>
      </div>
      {dialog}
    </details>
  );
}

function BatchHead({ batch }: { batch: BatchView }) {
  const state = batch.paused ? <Badge tone="danger">Paused</Badge>
    : batch.state === "draft" ? <Badge>Not started</Badge>
      : batch.state === "running" ? <Badge tone="accent">Running</Badge>
        : batch.state === "done" ? <Badge tone="success">Done</Badge>
          : batch.state === "discarded" ? <Badge tone="draft">Abandoned</Badge> : <Badge tone="draft">Ended</Badge>;
  const added = batch.questions.filter((q) => q.stage === "added").length;
  return (
    <div className="stack-s">
      <div className="page-head">
        <div className="page-head__title">
          <span className="eyebrow">Issue #{batch.issue} · as a batch</span>
          <h1 className="t-h1">{batch.title}</h1>
          <p className="row-s">{state}
            <span className="muted small">
              {batch.questions.length} question{batch.questions.length === 1 ? "" : "s"} · {added} in the bank
              {batch.state === "running" ? ` · ${batch.running} at work, at most ${batch.max_runs} at once` : ""}
              {batch.category ? ` · new questions in ${batch.category}` : ""}
            </span>
          </p>
        </div>
      </div>
    </div>
  );
}

/*
 * When the batch has ended: a Next bar (next/batch.json). Done: every question is in the bank,
 * and Download all for Moodle gives them in one file; Make a quiz from these starts a quiz with
 * them. Ended with some not in the bank: the same for those that are. Abandoned: back to the issue.
 */
function BatchEnding({ bank, batch }: { bank: string; batch: BatchView }) {
  const inBank = batch.questions.filter((q) => q.stage === "added" && q.path).map((q) => q.path);
  const vars = { number: batch.issue, closed: batch.closed_request ? ", and the issue is closed" : "",
    added: inBank.length === 1 ? "1 question" : `${inBank.length} questions` };
  const params = { bank, number: batch.issue };
  const steps = {
    download_all_for_moodle: inBank.length ? <MoodleDownload target={{ kind: "questions", bank, paths: inBank }} label={verbLabel("download_all_for_moodle")} /> : false,
    make_quiz: inBank.length ? newQuizHref(bank, inBank) : false,
  } as const;
  if (batch.state === "done") return <NextSteps page="batch" state="done" vars={vars} params={params} on={steps} />;
  // Ended with nothing in the bank (every question stopped or failed): no download, no drafts to point to.
  if (batch.state === "ended") return <NextSteps page="batch" state={inBank.length ? "ended" : "ended_none"} vars={vars} params={params} on={steps} />;
  if (batch.state === "discarded" && !batch.discard_pending) return <NextSteps page="batch" state="abandoned" vars={vars} params={params} />;
  return null;
}

function Needs({ batch, busy, onResume, onRelease }: {
  batch: BatchView; busy: string; onResume: () => void; onRelease: () => void;
}) {
  if (!batch.needs.length) return null;
  // The lines with no action of their own (plans ready, reviews waiting, problems), in one quiet strip.
  const quiet = batch.needs.filter((n) => !n.startsWith("The first")
    && !n.startsWith("The app restarted") && !n.startsWith("Question "));
  return (
    <div className="stack-s" aria-label="Waiting for you">
      {batch.paused === "restart" ? (
        <div className="flag-strip" role="alert">
          <Icon name="alert" /><span><b>The app restarted</b>, and the Planners' conversations went with it. Their drafts
            and plans are kept: resuming starts each Planner again on its draft.</span><span className="grow" />
          <Button size="sm" kind="primary" loading={busy === "resume"} loadingLabel="Resuming…" onClick={onResume}>{verbLabel("resume")}</Button>
        </div>
      ) : null}
      {batch.questions.some((q) => q.problem) ? (
        <div className="flag-strip">
          <Icon name="alert" /><span>{batch.questions.filter((q) => q.problem).length === 1 ? "A question" : "Some questions"} couldn't start (the reason is on its row).</span>
          <span className="grow" />
          <Button size="sm" loading={busy === "resume"} loadingLabel="Trying…" onClick={onResume}>Try again</Button>
        </div>
      ) : null}
      {batch.trial_held ? (
        <div className="flag-strip">
          <span>{batch.needs.find((n) => n.startsWith("The first"))}</span><span className="grow" />
          <Button size="sm" loading={busy === "release"} loadingLabel="Starting…" onClick={onRelease}>Build the rest anyway</Button>
        </div>
      ) : null}
      {quiet.length ? (
        <div className="flag-strip flag-strip--quiet"><Icon name="info" /><span>{quiet.join(" ")}</span></div>
      ) : null}
    </div>
  );
}

function QuestionRow({ bank, number, q, serverTime, ticked, busy, onTick, onHandBack, onStopWaiting, onSend, onAdded }: {
  bank: string; number: number; q: BatchQuestionView; serverTime: string; ticked: boolean; busy: string;
  onTick: (on: boolean) => void; onHandBack: () => void; onStopWaiting: () => void; onSend: () => void;
  onAdded: (batch: BatchView) => void;
}) {
  const bankPath = `/banks/${encodeURIComponent(bank)}`;
  // A question whose conversation stopped (a colleague saved the draft first, or an error) carries on in one
  // click, in this batch, from the draft as it is now (team run 3: Q6 stayed stopped for two rounds).
  const carryOn = useCarryOnWithAI();
  const [carrying, setCarrying] = useState(false);
  const [carryProblem, setCarryProblem] = useState<string | null>(null);
  const theirs = q.ended_why.includes("saved a newer version");
  const canCarryOn = (q.stage === "crashed" || q.stage === "stopped" || q.stage === "kept") && !!q.branch && !!q.path;
  const carry = () => {
    setCarrying(true);
    setCarryProblem(null);
    carryOn(bank, q.branch, q.path).then((refused) => { setCarrying(false); setCarryProblem(refused); });
  };
  return (
    <tr className={q.can_approve ? "is-ready" : undefined}>
      <td>{q.can_approve ? (
        <input type="checkbox" checked={ticked} aria-label={`Select the plan of question ${q.position}`} onChange={(e) => onTick(e.target.checked)} />
      ) : null}</td>
      <td className="wrap">
        <div><b>Q{q.position}. {q.title}</b></div>
        <div className="muted small row-s">
          {q.issue ? <Link to={requestHref(bank, q.issue)}>#{q.issue}</Link> : <span>sub-issue made when the batch starts</span>}
          <span>· {q.mode === "EDIT" ? `changes ${q.path}` : "a new question"}</span>
          {q.follows.length ? <span>· follows {q.follows.map((p) => `Q${p}`).join(", ")}</span> : null}
        </div>
        {q.problem ? <div className="field-error small"><Icon name="alert" /><span>{q.problem}</span></div> : null}
        {q.taken_over ? <div className="small muted">You're talking to its Planner: the Coordinator only suggests to it.</div> : null}
        {q.add_failed ? <div className="field-error small"><Icon name="alert" /><span>Add to bank stopped on an error before the merge. The draft is safe.</span></div> : null}
        {q.ended_why && !q.add_failed ? <div className="small muted">{q.ended_why}</div> : null}
        {carryProblem ? <div className="field-error small" role="alert"><Icon name="alert" /><span>{carryProblem}</span></div> : null}
        {q.suggested ? (
          // The Coordinator's cross-check (issue #45): what it suggests, sent by you with one click.
          <div className="batch-suggested small">
            <div className="eyebrow">The Coordinator suggests</div>
            <p>{q.suggested}</p>
            {q.suggestion_sent_at ? <span className="muted">Sent to its Planner at {q.suggestion_sent_at.slice(11, 16)}.</span> : (
              <Button size="sm" kind="secondary" loading={busy === `send${q.position}`} loadingLabel="Sending…"
                disabled={!!q.why_not_send} reason={q.why_not_send || undefined} onClick={onSend}>Send to Q{q.position}'s Planner</Button>
            )}
          </div>
        ) : null}
      </td>
      <td>
        <Badge tone={STAGE_TONE[q.stage]}>{q.stage_words}</Badge>
        {q.since ? <div className="muted small">{forHowLong(q.since, serverTime)}</div> : null}
        {q.doing ? (
          <div className="row-s small batch-doing" aria-live="polite"><span className="pulse pulse--live" aria-hidden="true" />
            <span>{q.doing}{q.doing_since ? <span className="muted"> · {agoWords(q.doing_since, serverTime)}</span> : null}</span></div>
        ) : null}
      </td>
      <td>
        <div className="btn-group">
          {q.sitting ? <Button size="sm" to={`${bankPath}/ai/${encodeURIComponent(q.sitting)}`}>
            {q.stage === "review" ? `Review Q${q.position}` : `Open Q${q.position}'s conversation`}</Button> : null}
          {q.pr_url ? <a className="small on-github" href={q.pr_url} target="_blank" rel="noreferrer" title="Its draft on GitHub">
            On GitHub ↗<span className="sr-only"> (opens GitHub)</span></a> : null}
          {q.taken_over ? <Button size="sm" kind="quiet" loading={busy === `back${q.position}`} loadingLabel="…" onClick={onHandBack}
            title={`You talked to Q${q.position}'s Planner, so the Coordinator only proposes to it now. Hand it back to let the Coordinator steer it again.`}>
            Hand back</Button> : null}
          {q.stage === "waiting" ? <Button size="sm" loading={busy === `wait${q.position}`} loadingLabel="Starting…" onClick={onStopWaiting}
            title={`Start its Planner now, without the plan of ${q.follows.map((p) => `Q${p}`).join(", ")}`}>Start now</Button> : null}
          {canCarryOn && !q.add_failed ? <Button size="sm" kind={theirs ? "primary" : "secondary"} loading={carrying}
            loadingLabel="Starting…" onClick={carry}>{theirs ? "Carry on from their version" : verbLabel("carry_on_with_ai")}</Button> : null}
          {q.add_failed ? <AddToBank target={{ kind: "batch", bank, n: number, position: q.position }} label="Add to bank again"
            kind="secondary" size="sm" onDone={(result) => { if (result.kind === "batch") onAdded(result.batch); }} /> : null}
        </div>
      </td>
    </tr>
  );
}

/*
 * The batch plan (agents/batch.py, Michele 2026-11-26): what every question shares, then a row for each
 * ("Q1 ..."), written by the Coordinator or by you, editable like a question's plan and approved by you;
 * every Planner reads it. An edit saves onto the version you opened (refused when someone saved since),
 * and an approval holds only for the version shown. The documents it works from are named here too.
 */
function BatchPlan({ bank, batch, busy, onSave, onApprove, onSources }: {
  bank: string; batch: BatchView; busy: string;
  onSave: (text: string, version: number) => Promise<boolean>; onApprove: (version: number) => void; onSources: (names: string[]) => void;
}) {
  const plan = batch.batch_plan;
  // A batch that has ended (done, ended, abandoned): its plan is kept to read, no longer to edit or approve
  // (tester, 2026-12-04: Edit the batch plan and Choose documents were still offered on an abandoned batch).
  const over = batch.state === "done" || batch.state === "ended" || batch.state === "discarded";
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [picking, setPicking] = useState(false);
  const [materials, setMaterials] = useState<MaterialItem[] | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  // The version the editor was opened on, and its text: what "untouched" means below.
  const [openedOn, setOpenedOn] = useState({ version: 0, text: "" });
  // A version saved while the editor is open (the Coordinator writing it as you asked, 2026-12-03): with a
  // draft you haven't touched, the editor closes and the new version shows, with Approve (the box stayed
  // empty under a "version 1" badge). A draft you have changed is kept, and the note below says a newer
  // version came.
  const liveVersion = plan?.version ?? 0;
  useEffect(() => {
    if (editing && liveVersion !== openedOn.version && draft === openedOn.text) setEditing(false);
  }, [editing, liveVersion, draft, openedOn]);
  if (!plan) return null;  // an older server: no batch plan to show
  const sources = batch.sources ?? [];
  const open = () => { setDraft(plan.text); setOpenedOn({ version: plan.version, text: plan.text }); setEditing(true); };
  // Your changed draft, with a newer version saved since you opened it.
  const newer = editing && plan.version !== openedOn.version;
  const pick = () => {
    setPicked(sources);
    setPicking(true);
    if (materials === null) api.materials(bank).then((r) => setMaterials(r.materials), () => setMaterials([]));
  };
  return (
    <section className="card stack-s" aria-labelledby="bplan-h">
      <div className="spread">
        <h2 className="t-h3" id="bplan-h">Batch plan</h2>
        {plan.version ? (
          <Badge tone={plan.approved ? "success" : "warning"}>
            {plan.approved ? "Approved" : "Waits for your approval"} · version {plan.version}, {plan.by === "person" ? "yours" : "the Coordinator's"}
          </Badge>
        ) : null}
      </div>
      <p className="muted small">What every question shares, then a row for each (Q1, Q2, …) with its aim and, when the batch
        works from documents, its pages. Every Planner reads it. The Coordinator writes it with you; you can edit it, and you
        approve it before the batch starts.</p>
      {editing ? (
        <div className="stack-s">
          <label className="label" htmlFor="bplan-text">The batch plan</label>
          {newer ? (
            <div className="batch-plan__newer stack-s" role="status">
              <p className="small">{plan.by === "person" ? "You saved" : "The Coordinator saved"} version {plan.version} while
                you were editing. Saving yours replaces it.</p>
              <div><Button size="sm" kind="secondary" onClick={open}>Show version {plan.version} instead</Button></div>
            </div>
          ) : null}
          <textarea id="bplan-text" className="input" rows={14} value={draft} onChange={(e) => setDraft(e.target.value)} />
          <div className="btn-group">
            {/* Saved onto the version shown in the note when there is one: you have seen it, so yours replaces it. */}
            <Button kind="primary" disabled={!draft.trim()} reason={!draft.trim() ? "Write the plan first" : undefined}
              // The editor stays open until the save went through: a refusal (a newer version saved meanwhile)
              // used to close it and lose what was typed (tester, 2026-12-04).
              loading={busy === "plan-save"} loadingLabel="Saving…"
              onClick={() => { onSave(draft, plan.version).then((saved) => { if (saved) setEditing(false); }); }}>
              {newer ? `Save mine over version ${plan.version}` : "Save the batch plan"}</Button>
            <Button kind="quiet" onClick={() => setEditing(false)}>Cancel</Button>
          </div>
        </div>
      ) : plan.version ? (
        <p className="batch-plan__text">{plan.text}</p>
      ) : over ? (
        <p className="muted small">No batch plan was written for this batch.</p>
      ) : (
        <p className="muted small">No batch plan yet: ask the Coordinator to write one, or write it yourself.</p>
      )}
      {!editing && !over ? (
        <div className="btn-group">
          {plan.version && !plan.approved ? (
            <Button kind="primary" loading={busy === "plan-approve"} loadingLabel="Approving…" onClick={() => onApprove(plan.version)}>
              Approve the batch plan</Button>
          ) : null}
          <Button kind="secondary" icon="edit" onClick={open}>{plan.version ? "Edit the batch plan" : "Write the batch plan"}</Button>
        </div>
      ) : null}
      <div className="stack-s">
        <p className="small"><b>Documents it works from:</b> {sources.length ? sources.join(", ") : "none"}</p>
        {picking ? (
          <div className="stack-s">
            {materials === null ? <p className="muted small" role="status"><span className="spinner" aria-hidden="true" />Reading your materials…</p>
              : materials.length ? materials.map((m) => (
                <label className="check" key={m.name}>
                  <input type="checkbox" checked={picked.includes(m.name)}
                    onChange={(e) => setPicked((p) => (e.target.checked ? [...p, m.name] : p.filter((n) => n !== m.name)))} />
                  <span>{m.name}{m.state === "no_text" ? " (no text to read: a scan)" : ""}</span>
                </label>
              )) : <p className="muted small">No materials yet: add them on the Materials page.</p>}
            <div className="btn-group">
              <Button kind="secondary" loading={busy === "sources"} loadingLabel="Saving…"
                onClick={() => { onSources(picked); setPicking(false); }}>Use these documents</Button>
              <Button kind="quiet" onClick={() => setPicking(false)}>Cancel</Button>
            </div>
          </div>
        ) : over ? null : (
          <div><Button size="sm" kind="quiet" onClick={pick}>Choose documents</Button></div>
        )}
      </div>
    </section>
  );
}

/*
 * The Coordinator's check of the plans while they are made (Michele, 2026-11-26: "automated unless the
 * user intervenes"): once every running Planner's plan is ready, it checks them against the batch plan
 * and each other and sends a Planner its change itself, a few at most, never to one you are talking to.
 * Switched off here, its changes wait for you to send them. What it did, newest last.
 */
function Coordination({ batch, busy, onSwitch }: { batch: BatchView; busy: boolean; onSwitch: (on: boolean) => void }) {
  const on = batch.auto_coordinate ?? true;
  const notes = batch.coordination ?? [];
  return (
    <div className="stack-s">
      <label className="check">
        <input type="checkbox" checked={on} disabled={busy} onChange={(e) => onSwitch(e.target.checked)} />
        <span>The Coordinator checks the plans and sends the Planners its changes itself</span>
      </label>
      {batch.plan_check ? (
        <p className="muted small">Checks so far: {batch.plan_check.checks} of at most {batch.plan_check.most}
          {batch.plan_check.due ? "; one is due now" : ""}.</p>
      ) : null}
      {notes.length ? (
        <ul className="stack-xs small" aria-label="What the Coordinator did">
          {notes.map((n, i) => <li key={`${n.at}-${i}`}><span className="muted">{n.at.slice(11, 16)}</span> {n.text}</li>)}
        </ul>
      ) : null}
    </div>
  );
}
