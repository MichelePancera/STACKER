/*
 * One issue (issue #5; docs/ui_restructure.md 2.4 P11, 4.2, 8.8): what's needed, who is
 * working on it, its sub-issues, the drafts made for it, and the discussion. Every button
 * is a GitHub write the person asked for: Start working on this, Stop working on it,
 * Assign, Comment, Close or Reopen, Edit, Add a sub-issue; or Run as a batch, which only
 * reads the issue until its batch is started.
 *
 *   /banks/<bank>/requests/<number>            (?start=1: opens with its Start dialog, from a Waiting line)
 *
 * Its next steps sit in the head (next/request.json): Start working on this, or Run as a
 * batch when it has two or more open sub-issues; Open the batch while one is going; See the
 * draft once one is open. Its drafts open as drafts, each with Add to bank when it has
 * something to add; a Next bar then says it is in the bank.
 *
 * Someone else on it shows as a soft flag (decision 38's "Anna has been working on this
 * since Tuesday"): Ask them on GitHub, or Continue anyway. Never a lock.
 */
import { useCallback, useEffect, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import { ApiError, workApi, type DraftBrief, type RequestChange, type RequestFull } from "../api";
import { draftHref, plural, useBankQuestions } from "../bankData";
import { Prose } from "../chat/ChatPanel";
import { NextSteps } from "../components/NextSteps";
import { verbLabel } from "../components/nextActions";
import { BackLink, Badge, Button, ErrorCard, Icon, MenuButton, useToast } from "../components/ui";
import { MoodleDownload } from "../moodle/MoodleDownload";
import { useScreen } from "../chat/useChat";
import { hrefFor } from "../shell/pages";
import { AddToBank } from "../work/AddToBank";
import { NewRequestDialog, StartWorkingDialog } from "../work/dialogs";
import { OnGitHub, PeopleMenu, WorkFlag } from "../work/parts";
import { draftConfirm, goingBatchOf, IssueQuestions, issueQuestions, openSubIssues, useBankBatches, useRunAsBatch } from "../work/todo";
import { holdsOf, nameFromFile, quizDraftHref, quizOf } from "../work/waiting";
import { forgetBankWork, personName, requestHref, sinceWords } from "../work/workData";
import { APP_NAME } from "../shell/appName";

/* What was just added from this page, for its Next bar. */
type Added = { paths: string[]; titles: string[]; quiz: string };

export function RequestPage() {
  const params = useParams();
  const bank = params.bank ?? "";
  const number = Number(params.number);
  const [query, setQuery] = useSearchParams();
  const toast = useToast();
  const { listing } = useBankQuestions(bank);
  const batches = useBankBatches(bank);
  const asBatch = useRunAsBatch(bank);
  const [loaded, setRequest] = useState<RequestFull | null>(null);
  // The issue read last, shown only while it is the one in the address (a sub-issue's link changes it).
  const request = loaded && loaded.number === number ? loaded : null;
  const [error, setError] = useState<ApiError | null>(null);
  const [people, setPeople] = useState<string[]>([]);
  const [busy, setBusy] = useState("");
  const [problem, setProblem] = useState<{ what: string; error: ApiError } | null>(null);
  const [dialog, setDialog] = useState<"" | "start" | "sub">("");
  const [editing, setEditing] = useState<{ title: string; body: string } | null>(null);
  const [comment, setComment] = useState("");
  const [added, setAdded] = useState<{ number: number; what: Added } | null>(null);

  const read = useCallback(() => {
    setError(null);
    workApi.request(bank, number).then(setRequest, (e: ApiError) => setError(e));
  }, [bank, number]);
  useEffect(() => { read(); }, [read]);
  useEffect(() => { workApi.people(bank).then((p) => setPeople(p.people), () => setPeople([])); }, [bank]);
  useEffect(() => { document.title = `${request ? request.title : `Issue #${number}`} · ${APP_NAME}`; }, [request, number]);
  useScreen({ page: "request", bank_name: bank, request_number: number, title: request?.title });

  // ?start=1 (a Waiting line's "Start working on this…"): the issue opens with its Start dialog, once,
  // and never makes a draft by itself. The query goes, so Back and a reload don't open it again.
  const wantsStart = query.get("start") === "1";
  useEffect(() => {
    if (!wantsStart || !request) return;
    if (request.state === "OPEN") setDialog("start");
    setQuery((q) => { q.delete("start"); return q; }, { replace: true });
  }, [wantsStart, request, setQuery]);

  /* One write to GitHub: busy while it runs, then read the issue again; a failure is shown where it happened. */
  const write = (what: string, run: () => Promise<unknown>, done?: string, after?: () => void) => {
    setBusy(what);
    setProblem(null);
    run().then(() => {
      forgetBankWork(bank);
      if (done) toast(done, true);
      after?.();
      read();
    }, (e: ApiError) => setProblem({ what, error: e })).finally(() => setBusy(""));
  };
  const change = (what: string, c: RequestChange, done?: string) => write(what, () => workApi.change(bank, number, c), done);
  const issuesHref = hrefFor("requests", { bank });

  if (error) {
    return (
      <div className="page page--narrow stack">
        <BackLink to={issuesHref} label="Issues" />
        <ErrorCard title={error.status === 502 ? `We couldn't read issue #${number} from GitHub.` : `There is no issue #${number} here.`}
          safe="Nothing was changed." actions={<Button onClick={read}>Try again</Button>} details={`${error.status || "no answer"}: ${error.detail}`} />
      </div>
    );
  }
  if (!request) {
    return (
      <div className="page page--narrow stack">
        <BackLink to={issuesHref} label="Issues" />
        <h1 className="t-h1">Issue #{number}</h1>
        <p className="row-s muted" role="status"><span className="spinner" aria-hidden="true" />Reading the issue from GitHub…</p>
      </div>
    );
  }

  const me = request.me;
  const open = request.state === "OPEN";
  const mine = request.assignees.includes(me);
  const others = request.assignees.filter((a) => a !== me);
  const titleOf = (path: string) => listing?.questions.find((q) => q.path === path)?.title || nameFromFile(path);
  const failed = (what: string) => problem?.what === what
    ? <ErrorCard title="GitHub didn't take the change." safe={problem.error.detail} /> : null;
  const batch = goingBatchOf(batches, number);
  // A question of a going batch: its Planner is started there, never a second one from here (2026-12-28).
  const inBatch = !batch && request.parent ? goingBatchOf(batches, request.parent.number) : undefined;
  const anyBatch = batches?.some((b) => b.issue === number) ?? false;
  const justAdded = added?.number === number ? added.what : null;

  // The head's steps (next/request.json), in this order; none on a closed issue, or while someone else is on it
  // and nobody has started (the soft flag below has its own two ways: ask them, or continue anyway).
  const firstDraft = request.drafts[0];
  const headState = !open || justAdded ? null
    : batch ? "batch" : inBatch ? "in_batch"
      : firstDraft ? "started"
        : others.length && !mine ? null
          : openSubIssues(request) >= 2 ? "not_started_batch" : "not_started";
  const seeFirst = !firstDraft ? false
    : holdsOf(firstDraft).includes("quiz") ? quizDraftHref(bank, firstDraft)
      : firstDraft.questions[0] ? draftHref(bank, firstDraft.questions[0]) : false;

  // Who is on it, and what to do about it.
  let status;
  if (!open) {
    status = (
      <div className="flag-strip flag-strip--quiet">
        <Badge tone={request.state_reason === "NOT_PLANNED" ? "" : "success"}>{request.state_reason === "NOT_PLANNED" ? "Closed: not planned" : "Closed: done"}</Badge>
        <span className="muted small">{sinceWords(request.closed)}</span><span className="grow" />
        <Button size="sm" loading={busy === "state"} loadingLabel="Reopening…" onClick={() => change("state", { state: "open" }, "Reopened.")}>Reopen</Button>
      </div>
    );
  } else if (mine) {
    status = (
      <div className="flag-strip flag-strip--quiet">
        <WorkFlag logins={request.assignees} me={me} /><span className="grow" />
        <Button size="sm" kind="quiet" loading={busy === "assign"} loadingLabel="Saving…"
          onClick={() => change("assign", { remove_assignees: [me] }, "You're no longer marked as working on it. Its drafts stay.")}>{verbLabel("stop_working")}</Button>
      </div>
    );
  } else if (others.length) {
    status = (
      <div className="flag-strip">
        <WorkFlag logins={others} me={me} /><span className="grow" />
        <a className="btn btn--sm" href={request.url} target="_blank" rel="noreferrer">Ask {others.length === 1 ? others[0] : "them"} on GitHub</a>
        <Button size="sm" onClick={() => setDialog("start")}>Continue anyway</Button>
      </div>
    );
  } else {
    status = (
      <div className="flag-strip flag-strip--quiet">
        <span className="muted small">Nobody is working on this yet.</span>
      </div>
    );
  }

  return (
    <div className="page page--narrow stack-l">
      <div className="stack">
        <BackLink to={issuesHref} label="Issues" />
        <div className="page-head">
          <div className="page-head__title">
            <h1 className="t-h1">{request.title}</h1>
            <p className="muted small">
              Issue #{request.number} · opened by {personName(request.opened_by, me).replace(/^You$/, "you")} · {sinceWords(request.opened)}
              {request.parent ? <> · part of <Link to={requestHref(bank, request.parent.number)}>#{request.parent.number} {request.parent.title}</Link></> : null}
              {" · "}<OnGitHub url={request.url} number={request.number} />
            </p>
          </div>
          <div className="btn-group">
            {open ? (
              <PeopleMenu id="assign" people={people} me={me} assigned={request.assignees}
                onToggle={(login, on) => change("assign", on ? { add_assignees: [login] } : { remove_assignees: [login] })} />
            ) : null}
            {open ? (
              <MenuButton id="close" right items={[
                { text: "Close: done", hint: "everything asked is made", onSelect: () => change("state", { state: "closed", reason: "completed" }, "Closed as done.") },
                { text: "Close: not planned", hint: "it won't be made", onSelect: () => change("state", { state: "closed", reason: "not planned" }, "Closed as not planned.") },
              ]} button={(o, toggle) => (
                <button type="button" className="btn btn--sm" aria-expanded={o} aria-haspopup="menu" onClick={toggle}><span>Close…</span></button>
              )} />
            ) : null}
            {/* A batch that has ended (or a closed issue's): still its own page, quietly. */}
            {anyBatch && headState !== "batch" ? (
              <Link className="btn btn--sm btn--quiet" to={hrefFor("batch", { bank, number })}><Icon name="layout" /><span>{verbLabel("open_batch")}</span></Link>
            ) : null}
          </div>
        </div>
        {headState ? (
          <NextSteps page="request" state={headState} vars={{ subs: openSubIssues(request) }}
            params={{ bank, number: inBatch ? inBatch.issue : number }}
            on={{
              start_working: () => setDialog("start"),
              run_as_batch: () => asBatch.run(number),
              see_draft: seeFirst,
            }} />
        ) : null}
        {asBatch.busy === number ? <p className="row-s muted small" role="status"><span className="spinner" aria-hidden="true" />Reading the issue and its sub-issues…</p> : null}
        {asBatch.problem?.number === number ? <ErrorCard title="It couldn't be run as a batch." safe={asBatch.problem.text} /> : null}
        {justAdded ? <AddedBar bank={bank} added={justAdded} /> : null}
        {status}
        {failed("assign")}{failed("state")}
      </div>

      <section className="card stack" aria-labelledby="needed">
        <div className="spread">
          <h2 className="eyebrow" id="needed">What's needed</h2>
          {editing ? null : <Button size="sm" kind="quiet" icon="edit" onClick={() => setEditing({ title: request.title, body: request.body })}>Edit</Button>}
        </div>
        {editing ? (
          <div className="stack">
            <div className="field">
              <label className="label" htmlFor="edit-title">Title</label>
              <input id="edit-title" className="input" value={editing.title} onChange={(e) => setEditing({ ...editing, title: e.target.value })} />
            </div>
            <div className="field">
              <label className="label" htmlFor="edit-body">Details</label>
              <textarea id="edit-body" className="textarea" rows={6} value={editing.body} onChange={(e) => setEditing({ ...editing, body: e.target.value })} />
            </div>
            {failed("edit")}
            <div className="btn-group">
              <Button kind="primary" size="sm" loading={busy === "edit"} loadingLabel="Saving…" disabled={!editing.title.trim()}
                onClick={() => write("edit", () => workApi.change(bank, number, { title: editing.title, body: editing.body }), "Saved on GitHub.", () => setEditing(null))}>Save</Button>
              <Button kind="quiet" size="sm" onClick={() => setEditing(null)}>Cancel</Button>
            </div>
          </div>
        ) : request.body.trim() ? <div className="prose"><Prose text={request.body} /></div> : <p className="muted">No details.</p>}
      </section>

      {/* The questions this issue names (#35: a slot, empty until issues can name their questions). */}
      <IssueQuestions bank={bank} paths={issueQuestions(request)} titleOf={titleOf} />

      <section className="stack" aria-labelledby="subs">
        <div className="spread">
          <h2 className="t-h3" id="subs">Sub-issues{request.sub_total ? <span className="muted small"> · {request.sub_done} of {request.sub_total} done</span> : null}</h2>
          {open ? <Button size="sm" icon="plus" onClick={() => setDialog("sub")}>Add a sub-issue</Button> : null}
        </div>
        {request.sub_requests.length ? (
          <ul className="plain-list">
            {request.sub_requests.map((s) => (
              <li key={s.number} className="row-s">
                <Badge tone={s.state === "CLOSED" ? "success" : ""}>{s.state === "CLOSED" ? "Done" : "Open"}</Badge>
                <Link to={requestHref(bank, s.number)}>#{s.number} {s.title}</Link>
              </li>
            ))}
          </ul>
        ) : <p className="muted small">None. Split a big issue into parts, one question each, so several people can work on it.</p>}
      </section>

      <section className="stack" aria-labelledby="drafts">
        <h2 className="t-h3" id="drafts">Drafts</h2>
        {request.drafts.length ? (
          <div className="table-wrap">
            <table className="dtable todo-table">
              <caption className="sr-only">Drafts made for this issue</caption>
              <thead><tr><th scope="col">Question</th><th scope="col">Who is working on it</th><th scope="col"><span className="sr-only">Steps</span></th></tr></thead>
              <tbody>
                {request.drafts.map((d) => (
                  <IssueDraftRow key={d.branch} bank={bank} draft={d} me={me} titleOf={titleOf}
                    onAdded={(what) => { setAdded({ number, what }); read(); }} />
                ))}
              </tbody>
            </table>
          </div>
        ) : <p className="muted small">No open drafts. Start working on this makes one, tied to this issue.</p>}
      </section>

      <section className="stack" aria-labelledby="talk">
        <h2 className="t-h3" id="talk">Discussion{request.comments.length ? <span className="muted small"> · {plural(request.comments.length, "comment")}</span> : null}</h2>
        {request.comments.map((c, i) => (
          <article className="card stack-s" key={i} aria-label={`Comment by ${c.by}`}>
            <p className="small"><b>{personName(c.by, me)}</b> <span className="muted">· {sinceWords(c.at)}</span></p>
            <div className="prose"><Prose text={c.body} /></div>
          </article>
        ))}
        <div className="field">
          <label className="label" htmlFor="new-comment">Add a comment</label>
          <textarea id="new-comment" className="textarea" rows={3} value={comment} onChange={(e) => setComment(e.target.value)}
            placeholder="Everyone on this bank sees it, on GitHub too." />
        </div>
        {failed("comment")}
        <div>
          <Button size="sm" loading={busy === "comment"} loadingLabel="Sending…" disabled={!comment.trim()}
            onClick={() => write("comment", () => workApi.comment(bank, number, comment), undefined, () => setComment(""))}>Comment</Button>
        </div>
      </section>

      {dialog === "start" ? <StartWorkingDialog bank={bank} request={request} onClose={() => setDialog("")} /> : null}
      {dialog === "sub" ? (
        <NewRequestDialog bank={bank} parent={{ number: request.number, title: request.title }} onClose={() => setDialog("")}
          onMade={(n) => { setDialog(""); toast(`Sub-issue #${n} created.`, true); read(); }} />
      ) : null}
    </div>
  );
}

/* One of the issue's drafts: it opens as a draft (not the bank's version), with Add to bank when it has something to add. */
function IssueDraftRow({ bank, draft, me, titleOf, onAdded }: {
  bank: string; draft: DraftBrief; me: string; titleOf: (path: string) => string; onAdded: (what: Added) => void;
}) {
  const holds = holdsOf(draft);
  const isQuiz = holds.includes("quiz");
  const titles = draft.questions.map((p) => draft.titles[p] || titleOf(p));
  const canAdd = isQuiz || holds.includes("questions");
  return (
    <tr>
      <td className="wrap">
        {isQuiz ? <div><Link to={quizDraftHref(bank, draft)}><b>{quizOf(draft) || "A quiz"}</b></Link><span className="muted small"> · quiz</span></div>
          : draft.questions.length ? draft.questions.map((p, i) => <div key={p}><Link to={draftHref(bank, p)}><b>{titles[i]}</b></Link></div>)
            : <span className="muted">No question written yet</span>}
        <span className="muted small">Draft · not in your bank yet{holds.length === 1 && holds[0] === "plan" ? " · only its plan so far" : ""}</span>
      </td>
      <td><WorkFlag logins={draft.working} me={me} writing={draft.writing} stage={draft.stage} /></td>
      <td className="todo-steps-cell">
        <div className="todo-steps">
          {canAdd ? (
            <AddToBank target={{ kind: "draft", bank, branch: draft.branch }} titles={isQuiz ? [] : titles} {...draftConfirm(draft, me)}
              kind="secondary" size="sm" announce={false}
              onDone={() => onAdded({ paths: draft.questions, titles, quiz: isQuiz ? quizOf(draft) : "" })} />
          ) : null}
          <OnGitHub url={draft.url} number={draft.number} />
        </div>
      </td>
    </tr>
  );
}

/* After Add to bank on one of its drafts: in the bank, and Download for Moodle next. */
function AddedBar({ bank, added }: { bank: string; added: Added }) {
  const what = added.quiz ? "The quiz is" : added.titles.length === 1 ? `“${added.titles[0]}” is` : `${added.titles.length} questions are`;
  const download = added.quiz ? <MoodleDownload target={{ kind: "quiz", bank, quiz: added.quiz }} />
    : added.paths.length ? <MoodleDownload target={{ kind: "questions", bank, paths: added.paths }} /> : false;
  return (
    <NextSteps page="request" state="added" vars={{ what }} params={{ bank, path: added.paths[0] }}
      on={{ download_for_moodle: download, open_in_bank: added.quiz ? false : undefined }} />
  );
}
