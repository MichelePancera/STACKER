/*
 * Issues (issue #5; docs/ui_restructure.md 2.4 P10, 4.2, 8.8): the bank's GitHub
 * issues, in plain words. A place of its own in the top bar (it and In progress were To do's two tabs until 2026-11-09).
 * Each issue shows who is working on it, how far its sub-issues are, and the drafts made for
 * it. Yours come first (assigned to you, or with a draft you're on). New issue writes one
 * (kept for writing a first issue by hand: Michele, 2026-10-12).
 *
 * Each row offers the right start, in words:
 *   a batch is going for it               Open the batch
 *   yours, with a draft                   Open the issue
 *   two or more open sub-issues           Run as a batch (made in one click; its page opens)
 *   otherwise                             Start working on this (its dialog, here)
 *
 *   /banks/<bank>/requests            the open ones (?state=closed for the closed ones)
 *
 * Reading costs one GitHub call; nothing is created until a button says so.
 */
import { useEffect, useState } from "react";
import { ApiError, workApi } from "../api";
import { Link, useParams, useSearchParams } from "react-router";
import type { RequestItem } from "../api";
import { plural } from "../bankData";
import { NextSteps } from "../components/NextSteps";
import { verbLabel } from "../components/nextActions";
import { Badge, Button, Dialog, ErrorCard, Icon, MenuButton, SkeletonRows, useToast, type MenuEntry } from "../components/ui";
import { BackgroundNotes } from "../work/bankDialogs";
import { startCloseIssue, startDeleteIssue, useBackground } from "../work/deleting";
import { useScreen } from "../chat/useChat";
import { hrefFor } from "../shell/pages";
import { NewRequestDialog, StartWorkingDialog } from "../work/dialogs";
import { useOnThisComputer } from "../settings/parts";
import { onTheWeb, PeopleMenu, WorkFlag } from "../work/parts";
import { goingBatchOf, openSubIssues, TodoHead, useBankBatches, useRunAsBatch } from "../work/todo";
import { requestHref, sinceWords, useRequests } from "../work/workData";
import { APP_NAME } from "../shell/appName";

export function RequestsPage() {
  const bank = useParams().bank ?? "";
  const [params, setParams] = useSearchParams();
  const state = params.get("state") === "closed" ? "closed" : "open";
  const issues = useRequests(bank, state);
  const { data, error, reload } = issues;
  const batches = useBankBatches(bank);
  const asBatch = useRunAsBatch(bank);
  const toast = useToast();
  const here = useOnThisComputer(bank);
  const [dialog, setDialog] = useState<null | { kind: "new" } | { kind: "start"; request: RequestItem }>(null);
  useEffect(() => { document.title = `Issues · ${bank} · ${APP_NAME}`; }, [bank]);
  useScreen({ page: "requests", bank_name: bank });

  // Issues being closed or deleted in the background (work/deleting.ts): greyed; once done, hidden until the list is read again.
  const background = useBackground(bank, "issue");
  // A closed one leaves the Open list only; a deleted one leaves both.
  const goneFromHere = (r: RequestItem) => {
    const done = background.goneAs(String(r.number));
    return done === "Deleting…" || (done === "Closing…" && state === "open");
  };
  const requests = (data?.requests ?? []).filter((r) => !goneFromHere(r));
  const [deleting, setDeleting] = useState<RequestItem | null>(null);
  const me = data?.me ?? "";
  // Who can be put on an issue, for each row's Assign (issue #39: the list offered no way to hand work out).
  const [people, setPeople] = useState<string[]>([]);
  useEffect(() => { workApi.people(bank).then((p) => setPeople(p.people), () => setPeople([])); }, [bank]);
  const assign = (r: RequestItem, login: string, on: boolean) => {
    workApi.change(bank, r.number, on ? { add_assignees: [login] } : { remove_assignees: [login] }).then(() => {
      toast(on ? `${login === me ? "You are" : `${login} is`} on issue #${r.number}, and on its drafts.` : `${login} is off issue #${r.number}.`, true);
      reload();
    }, (e) => toast(e instanceof ApiError ? e.detail : String(e), false));
  };
  const yours = (r: RequestItem) => !!me && (r.assignees.includes(me) || r.drafts.some((d) => d.working.includes(me)));
  // Sub-issues sit under their parent when it is in the list too; yours first among the rest (the sort keeps GitHub's order otherwise).
  const shownAsChild = new Set(requests.filter((r) => r.parent && requests.some((p) => p.number === r.parent!.number)).map((r) => r.number));
  const top = requests.filter((r) => !shownAsChild.has(r.number)).sort((a, b) => Number(yours(b)) - Number(yours(a)));
  const childrenOf = (n: number) => requests.filter((r) => r.parent?.number === n);
  const newIssue = () => setDialog({ kind: "new" });

  // The head's steps: New issue, filled while the open issues are shown.
  const headState = !data ? null : state === "closed" ? "closed" : requests.length ? "list" : "empty";

  /* The row's one start, in words (see the top of this file). */
  const start = (r: RequestItem) => {
    const batch = goingBatchOf(batches, r.number);
    if (batch) return <Button size="sm" icon="layout" to={hrefFor("batch", { bank, number: r.number })}>{verbLabel("open_batch")}</Button>;
    if (yours(r) && r.drafts.length) return <Button size="sm" to={requestHref(bank, r.number)}>{verbLabel("open_issue")}</Button>;
    if (openSubIssues(r) >= 2) {
      return <Button size="sm" icon="layout" loading={asBatch.busy === r.number} loadingLabel="Reading the issue…"
        onClick={() => asBatch.run(r.number)}>{verbLabel("run_as_batch")}</Button>;
    }
    return <Button size="sm" onClick={() => setDialog({ kind: "start", request: r })}>{verbLabel("start_working")}</Button>;
  };

  let body;
  if (error) {
    body = <ErrorCard title="We couldn't read the issues from GitHub." safe="Nothing was changed; every issue is still there."
      actions={<Button onClick={reload}>Try again</Button>} details={`${error.status || "no answer"}: ${error.detail}`} />;
  } else if (!data) {
    body = <><p className="row-s muted" role="status"><span className="spinner" aria-hidden="true" />Reading the issues…</p><SkeletonRows n={3} /></>;
  } else if (!requests.length) {
    body = state === "open" ? null : <p className="muted">No closed issues.</p>;
  } else {
    const row = (r: RequestItem, child: boolean) => {
      const busyWord = background.busyWord(String(r.number));
      return (
      <tr key={r.number} className={[child ? "subrow" : "", busyWord ? "is-going" : ""].join(" ").trim() || undefined}
        aria-busy={busyWord ? true : undefined}>
        <td className="wrap">
          <Link to={requestHref(bank, r.number)}><b>{r.title}</b></Link>
          <br />
          <span className="muted small">
            {onTheWeb(r.url) ? <a href={r.url} target="_blank" rel="noreferrer" className="on-github" title="Open it on GitHub">#{r.number} on GitHub ↗</a> : <>#{r.number}</>}
            {" "}· opened by {r.opened_by === me ? "you" : r.opened_by} · {sinceWords(r.opened)}
            {r.parent && !child ? <> · part of <Link to={requestHref(bank, r.parent.number)}>#{r.parent.number}</Link></> : null}
            {r.sub_total ? <> · {r.sub_done} of {plural(r.sub_total, "sub-issue")} done</> : null}
            {r.drafts.length ? <> · {plural(r.drafts.length, "draft")}</> : null}
          </span>
          {asBatch.problem?.number === r.number
            ? <div className="field-error small" role="alert"><Icon name="alert" /><span>{asBatch.problem.text}</span></div> : null}
        </td>
        <td>{state === "closed"
          ? <Badge tone={r.state_reason === "NOT_PLANNED" ? "" : "success"}>{r.state_reason === "NOT_PLANNED" ? "Not planned" : "Done"}</Badge>
          : <div className="row-s"><WorkFlag logins={r.assignees} me={me} />
            <PeopleMenu id={`assign-${r.number}`} people={people} me={me} assigned={r.assignees}
              onToggle={(login, on) => assign(r, login, on)} /></div>}</td>
        <td>
          {busyWord ? <span className="row-s small"><span className="spinner" aria-hidden="true" />{busyWord}</span> : (
            <div className="row-s">
              {state === "closed" ? null : start(r)}
              <IssueMenu r={r} open={state === "open"} onDelete={() => setDeleting(r)}
                onClose={(reason) => startCloseIssue(bank, r.number, r.title, reason, toast)} />
            </div>
          )}
        </td>
      </tr>
      );
    };
    body = (
      <div className="table-wrap">
        <table className="dtable todo-table">
          <caption className="sr-only">{state === "open" ? "Open issues" : "Closed issues"}</caption>
          <thead><tr><th scope="col">Issue</th><th scope="col">{state === "open" ? "Who is working on it" : "Closed as"}</th><th scope="col"><span className="sr-only">Start</span></th></tr></thead>
          <tbody>{top.flatMap((r) => [row(r, false), ...childrenOf(r.number).map((c) => row(c, true))])}</tbody>
        </table>
      </div>
    );
  }

  return (
    <div className="page">
      <div className="stack">
        <TodoHead page="requests" bank={bank} list={issues}>
          {headState ? <NextSteps page="requests" state={headState} on={{ new_issue: newIssue }} /> : null}
        </TodoHead>
        <div className="row-s small" role="group" aria-label="Which issues">
          <button type="button" className="link-btn" aria-pressed={state === "open"} onClick={() => setParams({}, { replace: true })}>Open</button>
          <span className="muted" aria-hidden="true">·</span>
          <button type="button" className="link-btn" aria-pressed={state === "closed"} onClick={() => setParams({ state: "closed" }, { replace: true })}>Closed</button>
        </div>
        {/* A close or delete that didn't go through: said here, where it happened. */}
        <BackgroundNotes bank={bank} what="issue" />
        {body}
        <p className="muted small">{here ? "An issue says what's needed. It is kept with this bank, on this computer."
          : "An issue is the bank's GitHub issue: what's needed, and who is on it. “Working on it” is GitHub's assignee: a soft flag, never a lock."}</p>
      </div>
      {dialog?.kind === "new" ? (
        <NewRequestDialog bank={bank} onClose={() => setDialog(null)}
          onMade={(n) => { setDialog(null); toast(`Issue #${n} created. Nobody is working on it yet.`, true); }} />
      ) : null}
      {dialog?.kind === "start" ? <StartWorkingDialog bank={bank} request={dialog.request} onClose={() => setDialog(null)} /> : null}
      {deleting ? <DeleteIssueDialog bank={bank} r={deleting} onClose={() => setDeleting(null)} /> : null}
    </div>
  );
}

/*
 * A row's "⋯" (Michele, 2026-12-03: close or delete an issue from the list, without opening it).
 * Close is the issue page's own two (done, not planned) and asks nothing: it can be reopened.
 * Delete asks first: it can't be undone.
 */
function IssueMenu({ r, open, onClose, onDelete }: {
  r: RequestItem; open: boolean; onClose: (reason: "completed" | "not planned") => void; onDelete: () => void;
}) {
  const items: MenuEntry[] = open
    ? [{ text: "Close: done", hint: "everything asked is made", onSelect: () => onClose("completed") },
       { text: "Close: not planned", hint: "it won't be made", onSelect: () => onClose("not planned") }, "sep"]
    : [];
  items.push({ text: verbLabel("delete"), icon: "trash", onSelect: onDelete });
  return (
    <MenuButton id={`issue-more-${r.number}`} right items={items}
      button={(isOpen, toggle) => (
        <button type="button" className="icon-btn" aria-label={`More for issue #${r.number}`} title="Close or delete"
          onClick={toggle} aria-expanded={isOpen} aria-haspopup="menu"><Icon name="more" /></button>
      )} />
  );
}

/* Delete an issue: asked once, then done in the background (work/deleting.ts), the row greyed meanwhile. */
function DeleteIssueDialog({ bank, r, onClose }: { bank: string; r: RequestItem; onClose: () => void }) {
  const toast = useToast();
  const go = () => { startDeleteIssue(bank, r.number, r.title, toast); onClose(); };
  return (
    <Dialog alert title="Delete the issue?" onClose={onClose} foot={
      <>
        <Button kind="quiet" onClick={onClose}>Cancel</Button>
        <Button kind="danger" icon="trash" onClick={go}>Delete it</Button>
      </>
    }>
      <div className="stack">
        <p><b>#{r.number} {r.title}</b></p>
        <p>It is deleted on GitHub for everyone, with its comments, and can't be brought back. To keep a record of it,
          close it as not planned instead.</p>
        <p className="muted small">GitHub lets only the bank's admins delete an issue.</p>
      </div>
    </Dialog>
  );
}
