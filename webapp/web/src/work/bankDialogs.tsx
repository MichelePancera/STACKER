/*
 * Move to… and Delete… for a bank's questions, one or several (Michele, 2026-10-23;
 * the server's agents/bank_admin.py). Each dialog asks the server first what the change
 * would do (nothing is changed by asking) and shows every reason it can't, before the
 * person confirms. Confirming makes one pull request for the whole change and merges it
 * at once; when GitHub doesn't merge it, it says so and the change waits In progress.
 *
 * A category is a folder: moving into a new name makes it, and one left empty is gone.
 */
import { useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { ApiError, bankAdminApi, type BankChangeAction, type BankChangeCheck, type BankChangeDone, type DeletedQuestion } from "../api";
import { applyToRememberedList, editHref, fallbackTitle, forgetBankListing, plural, questionHref, shortDate, useBankQuestions } from "../bankData";
import { verbLabel } from "../components/nextActions";
import { Button, Dialog, ErrorCard, Icon, MenuButton, useToast, type MenuEntry } from "../components/ui";
import { hrefFor } from "../shell/pages";
import { dismissOutcome, startDelete, startDiscardDraft, useBackground, type What } from "./deleting";
import { OnGitHub, onTheWeb } from "./parts";
import { forgetBankWork } from "./workData";

const NEW = "\u0000new";      // the select's "A new category…" choice
const TOP = "";               // the bank's top, no category

interface ChangeProps {
  bank: string;
  paths: string[];
  titles?: Record<string, string>;
  onClose: () => void;
  /* After the change (merged or left waiting): the new paths of the moved questions. */
  onDone: (done: BankChangeDone) => void;
}

/* What the server says the change would do, asked again whenever the change changes. */
function useCheck(bank: string, action: BankChangeAction, paths: string[], category: string, ready: boolean) {
  const [state, setState] = useState<{ key: string; check: BankChangeCheck | null; problem: ApiError | null }>(
    { key: "", check: null, problem: null });
  const key = JSON.stringify([bank, action, paths, category]);
  useEffect(() => {
    if (!ready) return;
    let live = true;
    const timer = window.setTimeout(() => {
      bankAdminApi.check(bank, action, paths, category).then(
        (check) => { if (live) setState({ key, check, problem: null }); },
        (problem: ApiError) => { if (live) setState({ key, check: null, problem }); });
    }, 250);
    return () => { live = false; window.clearTimeout(timer); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, ready]);
  const current = state.key === key;
  return { check: current ? state.check : null, problem: current ? state.problem : null, checking: ready && !current };
}

/* A move made, with the dialog open until it is; a failure stays in the dialog. (A delete runs in the background: work/deleting.ts.) */
function useMove(bank: string, paths: string[], category: string, done: (d: BankChangeDone) => void) {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<ApiError | null>(null);
  const [waiting, setWaiting] = useState<BankChangeDone | null>(null);
  const go = () => {
    setBusy(true);
    setProblem(null);
    bankAdminApi.apply(bank, "move", paths, category).then((d) => {
      forgetBankWork(bank);
      if (!d.merged) { setWaiting(d); setBusy(false); return; }
      applyToRememberedList(bank, "move", paths, d.moved, category);
      const what = paths.length === 1 ? "The question was" : `${plural(paths.length, "question")} were`;
      toast(`${what} moved to ${category || "the top of the bank"}.`, true);
      done(d);
    }, (e: ApiError) => { setProblem(e); setBusy(false); });
  };
  return { go, busy, problem, waiting };
}

function Questions({ paths, titles }: { paths: string[]; titles?: Record<string, string> }) {
  return (
    <ul className="bank-change__list">
      {paths.map((p) => <li key={p}>{titles?.[p] || fallbackTitle(p)}</li>)}
    </ul>
  );
}

function Refusals({ check, problem, checking }: { check: BankChangeCheck | null; problem: ApiError | null; checking: boolean }) {
  if (problem) return <ErrorCard title="We couldn't check the change." safe={<>{problem.detail} Nothing was changed.</>} />;
  if (checking || !check) return <p className="muted small row-s" role="status"><span className="spinner" aria-hidden="true" />Checking…</p>;
  if (!check.refusals.length) return null;
  return (
    <div className="bank-change__refusals" role="alert">
      <p><b>It can't be done, because:</b></p>
      <ul>{check.refusals.map((r) => <li key={r}>{r}</li>)}</ul>
    </div>
  );
}

/* It was made, but GitHub didn't merge it: where it waits. */
export function Waiting({ done, onClose }: { done: BankChangeDone; onClose: () => void }) {
  return (
    <Dialog title="The change waits In progress" onClose={onClose} foot={<Button kind="primary" onClick={onClose}>OK</Button>}>
      <div className="stack">
        <p>{done.problem}</p>
        {onTheWeb(done.url) ? <p><a href={done.url} target="_blank" rel="noreferrer">See it on GitHub <Icon name="external" /></a></p> : null}
      </div>
    </Dialog>
  );
}

/*
 * The notes of background jobs (work/deleting.ts) on rows of kind `what` that didn't go through:
 * nothing was changed, and why; or, for a question delete, where it waits. Each stays until OK.
 */
export function BackgroundNotes({ bank, what }: { bank: string; what: What }) {
  const { outcomes } = useBackground(bank, what);
  return (
    <>
      {outcomes.map((o) => o.waiting
        ? <Waiting key={o.id} done={o.waiting} onClose={() => dismissOutcome(bank, o.id)} />
        : <ErrorCard key={o.id} title={o.title} safe={o.detail}
            actions={<Button onClick={() => dismissOutcome(bank, o.id)}>OK</Button>} />)}
    </>
  );
}

export function MoveDialog({ bank, paths, titles, categories, current, onClose, onDone }:
  ChangeProps & { categories: string[]; current?: string }) {
  const others = categories.filter((c) => c !== current);
  const [choice, setChoice] = useState(others.length ? others[0] : NEW);
  const [typed, setTyped] = useState("");
  const category = choice === NEW ? typed.trim() : choice;
  const ready = choice !== NEW || !!typed.trim();
  const { check, problem, checking } = useCheck(bank, "move", paths, category, ready);
  const apply = useMove(bank, paths, category, onDone);
  if (apply.waiting) return <Waiting done={apply.waiting} onClose={() => onDone(apply.waiting!)} />;
  const can = ready && !!check && !check.refusals.length;
  return (
    <Dialog title={paths.length === 1 ? "Move the question" : `Move ${plural(paths.length, "question")}`}
      onClose={onClose} blocking={apply.busy} foot={
        <>
          <Button kind="quiet" onClick={onClose} disabled={apply.busy}>Cancel</Button>
          <Button kind="primary" onClick={apply.go} loading={apply.busy} loadingLabel="Moving…" disabled={!can}>Move</Button>
        </>
      }>
      <div className="stack">
        {apply.problem ? <ErrorCard title="The question wasn't moved." safe={apply.problem.detail} /> : null}
        <Questions paths={paths} titles={titles} />
        <div className="field">
          <label className="label" htmlFor="move-to">Move to</label>
          <select id="move-to" className="select" value={choice} onChange={(e) => setChoice(e.target.value)}>
            {others.map((c) => <option key={c} value={c}>{c === TOP ? "The top of the bank (no category)" : c}</option>)}
            <option value={NEW}>A new category…</option>
          </select>
        </div>
        {choice === NEW ? (
          <div className="field">
            <label className="label" htmlFor="move-new">The new category</label>
            <input id="move-new" className="input" value={typed} onChange={(e) => setTyped(e.target.value)}
              placeholder="algebra / linear equations" autoComplete="off" spellCheck={false} />
            {/* A category's name: letters, numbers, spaces, - and _ (agents/planned_authoring.py _validate_save_path;
                spaces since 2026-12-04, Michele). */}
            <p className="hint">A slash makes a category inside another one. Letters, numbers, spaces, - and _.</p>
          </div>
        ) : null}
        {ready ? <Refusals check={check} problem={problem} checking={checking} /> : null}
        {can ? <p className="muted small">The move is recorded in the bank's history as one change. The question keeps its
          versions, numbered as before.</p> : null}
        <GitHubNote />
      </div>
    </Dialog>
  );
}

/* Tags… (2026-12-30: a tester with two questions ticked had to open each one's form): put on, or taken off, every ticked question. */
export function TagDialog({ bank, paths, titles, tagsNow, onClose, onDone }: ChangeProps & { tagsNow: string[] }) {
  const toast = useToast();
  const [typed, setTyped] = useState("");
  const [off, setOff] = useState<Set<string>>(new Set());
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<ApiError | null>(null);
  const [waiting, setWaiting] = useState<BankChangeDone | null>(null);
  const add = typed.split(",").map((t) => t.trim()).filter(Boolean);
  if (waiting) return <Waiting done={waiting} onClose={() => onDone(waiting)} />;
  const go = () => {
    setBusy(true);
    setProblem(null);
    bankAdminApi.apply(bank, "tag", paths, "", { add_tags: add, remove_tags: [...off] }).then((d) => {
      forgetBankWork(bank);
      if (!d.merged) { setWaiting(d); setBusy(false); return; }
      forgetBankListing(bank);
      toast(`${plural(paths.length, "question")} tagged.`, true);
      onDone(d);
    }, (e: ApiError) => { setProblem(e); setBusy(false); });
  };
  return (
    <Dialog title={paths.length === 1 ? "Tag the question" : `Tag ${plural(paths.length, "question")}`} onClose={onClose} blocking={busy} foot={
      <>
        <Button kind="quiet" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button kind="primary" onClick={go} loading={busy} loadingLabel="Tagging…" disabled={!add.length && !off.size}>Save the tags</Button>
      </>
    }>
      <div className="stack">
        {problem ? <ErrorCard title="The tags weren't changed." safe={problem.detail} /> : null}
        <Questions paths={paths} titles={titles} />
        <div className="field">
          <label className="label" htmlFor="tags-add">Tags to add</label>
          <input id="tags-add" className="input" value={typed} onChange={(e) => setTyped(e.target.value)} placeholder="exam, easy" autoFocus autoComplete="off"
            onKeyDown={(e) => { if (e.key === "Enter" && (add.length || off.size)) go(); }} />
          <p className="hint">Several are separated by commas. Search finds questions by them.</p>
        </div>
        {tagsNow.length ? (
          <fieldset className="pipe-set"><legend>Take off</legend>
            <div className="row">{tagsNow.map((t) => (
              <label key={t} className="row-s" data-explain="A tag to take off"><input type="checkbox" checked={off.has(t)}
                onChange={(e) => setOff((was) => { const now = new Set(was); if (e.target.checked) now.add(t); else now.delete(t); return now; })} />{t}</label>
            ))}</div>
          </fieldset>
        ) : null}
        <GitHubNote />
      </div>
    </Dialog>
  );
}

/* A question's new name, in one step: the whole editor opened for it, and its button waited for Enter (two testers, 2026-12-30). */
function RenameDialog({ bank, path, name, onClose, onDone }: { bank: string; path: string; name: string; onClose: () => void; onDone: (done: BankChangeDone) => void }) {
  const toast = useToast();
  const [typed, setTyped] = useState(name);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const [waiting, setWaiting] = useState<BankChangeDone | null>(null);
  if (waiting) return <Waiting done={waiting} onClose={() => onDone(waiting)} />;
  const ready = !!typed.trim() && typed.trim() !== name;
  const go = () => {
    setBusy(true);
    setProblem("");
    bankAdminApi.apply(bank, "rename", [path], "", { title: typed.trim() }).then((d) => {
      forgetBankWork(bank);
      setBusy(false);
      if (!d.merged) { setWaiting(d); return; }
      toast(`It is “${typed.trim()}” now.`, true);
      onDone(d);
    }, (e: ApiError) => { setProblem(e.detail); setBusy(false); });
  };
  return (
    <Dialog title="Rename the question" onClose={onClose} blocking={busy} foot={
      <>
        <Button kind="quiet" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button kind="primary" onClick={go} loading={busy} loadingLabel="Renaming…" disabled={!ready}>Rename</Button>
      </>
    }>
      <div className="stack">
        {problem ? <ErrorCard title="It wasn't renamed." safe={problem} /> : null}
        <label className="field"><span className="label">Its name</span>
          <input className="input" value={typed} onChange={(e) => setTyped(e.target.value)} autoFocus autoComplete="off" onFocus={(e) => e.target.select()}
            onKeyDown={(e) => { if (e.key === "Enter" && ready && !busy) go(); }} /></label>
        <p className="hint">In your bank at once. Students don't see it; Moodle does.</p>
      </div>
    </Dialog>
  );
}

/* Deleted questions (2026-12-30): what was taken out of the bank, and Bring it back. Before, only somebody who knows Git could. */
export function DeletedDialog({ bank, onClose }: { bank: string; onClose: () => void }) {
  const toast = useToast();
  const [gone, setGone] = useState<DeletedQuestion[] | null>(null);
  const [problem, setProblem] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState("");
  const [waiting, setWaiting] = useState<BankChangeDone | null>(null);
  useEffect(() => { bankAdminApi.deleted(bank).then((r) => setGone(r.questions), setProblem); }, [bank]);
  if (waiting) return <Waiting done={waiting} onClose={onClose} />;
  const back = (one: DeletedQuestion) => {
    setBusy(one.path);
    setProblem(null);
    bankAdminApi.apply(bank, "restore", [one.path]).then((d) => {
      setBusy("");
      forgetBankWork(bank);
      if (!d.merged) { setWaiting(d); return; }
      forgetBankListing(bank);
      setGone((all) => (all ?? []).filter((g) => g.path !== one.path));
      toast(`“${one.title}” is back in the bank.`, true);
    }, (e: ApiError) => { setBusy(""); setProblem(e); });
  };
  return (
    <Dialog title="Deleted questions" onClose={onClose} foot={<Button onClick={onClose}>Close</Button>}>
      <div className="stack">
        {problem ? <ErrorCard title={gone ? "The question wasn't brought back." : "We couldn't read them."} safe={problem.detail} /> : null}
        {!gone && !problem ? <p className="muted small row-s" role="status"><span className="spinner" aria-hidden="true" />Reading the bank's history…</p> : null}
        {gone && !gone.length ? <p className="muted">None: nothing deleted from this bank is missing from it.</p> : null}
        {gone?.length ? (
          <ul className="bank-change__list bank-change__list--rows">
            {gone.map((g) => (
              <li key={g.path} className="spread">
                <span><b>{g.title}</b> <span className="muted small">{[g.category, `deleted ${shortDate(g.when)} by ${g.by}`].filter(Boolean).join(" · ")}</span></span>
                <Button size="sm" icon="undo" onClick={() => back(g)} loading={busy === g.path} loadingLabel="Bringing it back…" disabled={!!busy && busy !== g.path}>Bring it back</Button>
              </li>
            ))}
          </ul>
        ) : null}
        {gone?.length ? <p className="muted small">It comes back as it was, for everyone who uses the bank.</p> : null}
      </div>
    </Dialog>
  );
}

/* Said in both dialogs (Michele, 2026-10-23): the change is made on GitHub, so it isn't instant. */
function GitHubNote() {
  return (
    <p className="row-s small icon-note"><Icon name="info" />
      <span>Any change here is made in the bank, for everyone who uses it, so it may take a few seconds.</span></p>
  );
}

/*
 * "Delete it" doesn't keep the dialog open while GitHub works (Michele, 2026-12-03): it starts the
 * delete in the background (work/deleting.ts) and closes; the bank's list shows the questions greyed,
 * with "Deleting…", and says there if it failed or waits. `onStarted`: the dialog has closed on a delete.
 */
export function DeleteDialog({ bank, paths, titles, onClose, onStarted }:
  Omit<ChangeProps, "onDone"> & { onStarted: () => void }) {
  const { check, problem, checking } = useCheck(bank, "delete", paths, "", true);
  const toast = useToast();
  const can = !!check && !check.refusals.length;
  const one = paths.length === 1;
  const go = () => { startDelete(bank, paths, paths.map((p) => titles?.[p] || fallbackTitle(p)), toast); onStarted(); };
  return (
    <Dialog alert title={one ? "Delete the question?" : `Delete ${plural(paths.length, "question")}?`}
      onClose={onClose} foot={
        <>
          <Button kind="quiet" onClick={onClose}>Cancel</Button>
          <Button kind="danger" icon="trash" onClick={go} disabled={!can}>
            {one ? "Delete it" : "Delete them"}</Button>
        </>
      }>
      <div className="stack">
        <Questions paths={paths} titles={titles} />
        <p>{one ? "It is taken out of the bank" : "They are taken out of the bank"} for everyone working on it, and from
          downloads for Moodle.</p>
        {check?.notes.map((n) => <p key={n} className="muted small">{n}</p>)}
        <Refusals check={check} problem={problem} checking={checking} />
        <GitHubNote />
      </div>
    </Dialog>
  );
}

/*
 * A question page's "⋯" (docs/ui_restructure.md 2.4 P4): its plan (`planTo`: the draft's, on a
 * draft), then, for a question in the bank, Move to… and Delete…; afterwards the page follows the
 * question, or goes back to the bank.
 */
/*
 * `shown`: the version on screen, in words ("Version 3, the current one"), and its commit; `draftUrl`:
 * the draft's own page on GitHub, when the page shows a draft. Details (docs/ui_restructure.md 2.4 P4
 * and 5: the file path, the ID number, On GitHub) were missing from the menu (the walk round of 2026-10-30).
 */
/*
 * Discard a draft (Michele, 2026-12-03): asked once, then done in the background (work/deleting.ts),
 * the dialog closed at once and the row greyed with "Discarding…". The server refuses while an
 * assistant works on it; the row's note says so.
 */
/* `onlyPath`: this question alone leaves a draft that holds several. */
export function DiscardDraftDialog({ bank, branch, name, others = [], onlyPath = "", onClose, onStarted }: {
  bank: string; branch: string; name: string; others?: string[]; onlyPath?: string; onClose: () => void; onStarted?: () => void;
}) {
  const toast = useToast();
  const go = () => { startDiscardDraft(bank, branch, name, toast, onlyPath); onClose(); onStarted?.(); };
  return (
    <Dialog alert title={onlyPath ? "Leave this question out?" : "Discard the draft?"} onClose={onClose} foot={
      <>
        <Button kind="quiet" onClick={onClose}>Cancel</Button>
        <Button kind="danger" icon="trash" onClick={go}>{onlyPath ? "Leave it out" : "Discard it"}</Button>
      </>
    }>
      <div className="stack">
        <p><b>{name}</b></p>
        <p>{onlyPath ? "This question is thrown away. The others stay in the draft."
          : "What was changed in this draft is thrown away. Your bank isn't touched: a question already in it stays as it is there."}</p>
        {others.length ? <p className="muted small">{others.join(", ")} {others.length === 1 ? "is" : "are"} working on it too.</p> : null}
      </div>
    </Dialog>
  );
}

export function QuestionMenu({ bank, path, planTo, shown, draftUrl, draftBranch, discard }: {
  bank: string; path: string; planTo: string; shown?: { words: string; commit: string } | null; draftUrl?: string; draftBranch?: string | null;
  discard?: () => void;   // on the draft's own page, which asks about it itself (one of a set is only left out)
}) {
  const navigate = useNavigate();
  const { listing } = useBankQuestions(bank);
  const [dialog, setDialog] = useState<"move" | "delete" | "details" | "discard" | "rename" | null>(null);
  const item = listing?.questions.find((q) => q.path === path);
  const titles = { [path]: item?.title || fallbackTitle(path) };
  const done = (d: BankChangeDone) => {
    setDialog(null);
    forgetBankListing(bank);
    const moved = d.merged ? d.moved[path] : undefined;
    navigate(moved ? questionHref(bank, moved) : hrefFor("questions", { bank }), { replace: !!moved });
  };
  const items: MenuEntry[] = [{ text: verbLabel("its_plan"), icon: "plan", onSelect: () => navigate(planTo) },
    ...(item || draftUrl ? [{ text: verbLabel("rename"), icon: "edit", // A draft is renamed in the editor: its name goes into the bank with the rest of it.
      onSelect: () => (item && !draftUrl ? setDialog("rename") : navigate(`${editHref(bank, path)}?rename=1`)) }] : []),
    { text: "Details", icon: "info", onSelect: () => setDialog("details") }];
  if (discard) items.push({ text: verbLabel("discard_draft"), icon: "trash", onSelect: discard });
  else if (draftBranch) items.push({ text: "Discard the draft…", icon: "undo", onSelect: () => setDialog("discard") });
  // Moving and deleting are for a question in the bank (a new question's draft isn't there yet).
  if (item) {
    items.splice(1, 0, { text: verbLabel("make_a_copy"), icon: "copy", onSelect: () => navigate(hrefFor("blank_question", { bank },
      { copy: path, ...(shown?.commit ? { at: shown.commit } : {}), name: `${titles[path]} (copy)`, ...(item.category ? { cat: item.category } : {}) })) });
    items.push("sep",
      { text: verbLabel("move_to"), icon: "chev-right", onSelect: () => setDialog("move") },
      { text: verbLabel("delete"), icon: "trash", onSelect: () => setDialog("delete") });
  }
  return (
    <>
      <MenuButton id="question-more" right
        items={items}
        button={(open, toggle) => (
          <button type="button" className="icon-btn" aria-label="More for this question" title="More for this question"
            onClick={toggle} aria-expanded={open} aria-haspopup="menu"><Icon name="more" /></button>
        )} />
      {dialog === "rename" && item ? <RenameDialog bank={bank} path={path} name={titles[path]} onClose={() => setDialog(null)}
        onDone={() => { setDialog(null); forgetBankListing(bank); }} /> : null}
      {dialog === "move" && item ? <MoveDialog bank={bank} paths={[path]} titles={titles} current={item.category}
        categories={[...new Set(listing!.questions.map((q) => q.category))].sort()} onClose={() => setDialog(null)} onDone={done} /> : null}
      {/* Deleting goes back to the bank at once: the question shows there, greyed, until it is gone. */}
      {dialog === "delete" && item ? <DeleteDialog bank={bank} paths={[path]} titles={titles} onClose={() => setDialog(null)}
        onStarted={() => { setDialog(null); navigate(hrefFor("questions", { bank })); }} /> : null}
      {dialog === "discard" && draftBranch ? <DiscardDraftDialog bank={bank} branch={draftBranch} name={titles[path]} onClose={() => setDialog(null)}
        onStarted={() => navigate(item ? questionHref(bank, path) : hrefFor("questions", { bank }))} /> : null}
      {dialog === "details" ? (
        <Dialog title="Details" onClose={() => setDialog(null)} foot={<Button kind="primary" onClick={() => setDialog(null)}>Close</Button>}>
          <dl className="details-list">
            <dt>File</dt><dd><code>{path}</code></dd>
            <dt>ID number</dt><dd>{item?.idnumber || <span className="muted">none</span>}</dd>
            <dt>Category</dt><dd>{item?.category || <span className="muted">not in your bank yet</span>}</dd>
            {item?.tags.length ? <><dt>Tags</dt><dd>{item.tags.join(", ")}</dd></> : null}
            {shown ? <><dt>Shown</dt><dd>{shown.words}{shown.commit ? <span className="muted small"> · commit <code>{shown.commit.slice(0, 7)}</code></span> : null}</dd></> : null}
          </dl>
          {draftUrl ? <p><OnGitHub url={draftUrl} /> <span className="muted small">(its draft)</span></p> : null}
        </Dialog>
      ) : null}
    </>
  );
}
