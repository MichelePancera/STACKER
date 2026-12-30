/*
 * The questions of a document (/banks/<bank>/documents/<run>): the exercises found in it, listed while the AI reads
 * (agents/document_run.py; Michele, 2026-12-29). Leaving the page stops nothing.
 *
 * One line of thought from top to bottom: what was found, keep what you want, make them, look at them, make their quiz.
 * What the AI read is shown as it will be asked, formulas drawn, because a slip in reading is cheap to put right here
 * and dear afterwards. What a computer can't mark is folded away with its reason, not hidden.
 */
import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router";
import { ApiError, documentApi, type DocumentQuestion, type DocumentView } from "../api";
import { useBankQuestions } from "../bankData";
import { inline } from "../chat/ChatPanel";
import { useScreen } from "../chat/useChat";
import { BackLink, Button, ErrorCard, Icon } from "../components/ui";
import { WrittenList } from "../components/WrittenList";
import { APP_NAME } from "../shell/appName";
import { hrefFor } from "../shell/pages";

const plural = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;
const pagesOf = (p: { first: number; last: number }) => (p.first === p.last ? `${p.first}` : `${p.first}–${p.last}`);

export function DocumentPage() {
  const { bank = "", run = "" } = useParams();
  const [view, setView] = useState<DocumentView | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState("");
  const [wish, setWish] = useState("");
  const [category, setCategory] = useState<string | null>(null);
  const { listing } = useBankQuestions(bank);
  useScreen({ page: "document", bank_name: bank });
  useEffect(() => { document.title = `${view?.name ?? "Document"} · ${APP_NAME}`; }, [view?.name]);

  const load = useCallback(() => documentApi.view(bank, run).then((v) => { setView(v); setFailure(null); }, (e: ApiError) => setFailure(e)), [bank, run]);
  useEffect(() => { setView(null); void load(); }, [load]);
  const atWork = !!view?.running || !!view?.making.running;
  useEffect(() => {
    if (!atWork) return;
    const timer = window.setInterval(() => { void load(); }, 1200);
    return () => window.clearInterval(timer);
  }, [atWork, load]);

  const act = async (what: string, go: () => Promise<DocumentView>) => {
    setBusy(what);
    setProblem("");
    try { setView(await go()); } catch (e) { setProblem(e instanceof ApiError ? e.detail : String(e)); }
    setBusy("");
  };

  if (failure && !view) {
    return (
      <div className="page page--narrow stack-l">
        <BackLink to={hrefFor("questions", { bank })} label="Questions" />
        <ErrorCard title="We couldn't open this document." safe={failure.detail} actions={<Button onClick={() => { void load(); }}>Try again</Button>} />
      </div>
    );
  }
  if (!view) return <div className="page page--narrow"><p className="muted" role="status">Opening the document…</p></div>;

  const left = view.questions.filter((q) => !q.made);
  const can = left.filter((q) => q.fit !== "no" || q.picked);
  const cannot = left.filter((q) => q.fit === "no" && !q.picked);
  const reading = view.parts.filter((p) => p.state === "running");
  const failed = view.parts.filter((p) => p.state === "failed");
  const unread = view.parts.some((p) => p.state === "stopped" || p.state === "failed");
  const made = view.making.items.filter((i) => i.state === "done");
  const inBank = made.length > 0 && !!listing && made.every((i) => listing.questions.some((q) => q.path === i.file));
  // Shown at once: a tick that waits for the server reads as one that didn't take. The answer, or a reload, settles it.
  const change: Change = (id, changes) => {
    setView((v) => v && { ...v, questions: v.questions.map((q) => (id === "*" || q.id === id ? { ...q, ...changes } : q)) });
    return act(id, () => documentApi.question(bank, run, id, changes).catch((e: ApiError) => { void load(); throw e; }));
  };

  return (
    <div className="page page--narrow stack-l">
      <BackLink to={hrefFor("questions", { bank })} label="Questions" />
      <div className="spread">
        <div>
          <h1 className="t-h1">Questions from {view.name}</h1>
          <p className="muted small">{plural(view.total_pages, "page")}{view.cost_usd >= 0.005 ? ` · AI cost so far $${view.cost_usd.toFixed(2)}` : ""}</p>
        </div>
        {view.running ? <Button kind="stop" size="sm" icon="stop" loading={view.stopping} loadingLabel="Stopping…" onClick={() => act("stop", () => documentApi.stop(bank, run))}>Stop</Button>
          : unread ? <Button size="sm" loading={busy === "go"} onClick={() => act("go", () => documentApi.go(bank, run))}>Read the rest</Button> : null}
      </div>

      <div className="stack-s" role="status">
        {view.running ? (
          <>
            <p className="row-s"><span className="pulse pulse--live" aria-hidden="true" />
              <span>Still reading, more may come. {reading.length ? `Reading page ${reading.map(pagesOf).join(", ")}` : "Starting"}. {plural(view.questions.length, "question")} so far.</span></p>
            <div className="doc-bar" aria-hidden="true"><span style={{ width: `${Math.max(4, Math.round((100 * view.pages_read) / Math.max(1, view.pages_asked)))}%` }} /></div>
          </>
        ) : view.questions.length ? null : !unread ? <p>No questions were found on these pages. Tell it below what to make of them.</p> : null}
        {failed.map((p) => <p className="field-error small" key={p.id}><Icon name="alert" /><span>Page {pagesOf(p)}: {p.said}</span></p>)}
      </div>

      {view.making.items.length ? (
        <WrittenList label="The questions being made" bank={bank} made={view.making} stop={() => { void act("makeStop", () => documentApi.makeStop(bank, run)); }}
          title={(done, of) => (view.making.running ? `Making them: ${done} of ${of} done` : `${done} of ${of} made`)}
          next={inBank ? (
            <div className="spread"><p className="small muted">They are in your bank.</p>
              <Button kind="primary" to={hrefFor("new_quiz", { bank }, { questions: made.map((i) => i.file).join(","), name: view.name })}>Make a quiz of them</Button></div>
          ) : undefined} />
      ) : null}

      {can.length ? (
        <section className="stack" aria-label="The questions found">
          <div className="spread">
            <div><h2 className="t-h2">{made.length ? "Still to make" : plural(can.length, "question")}</h2>
              <p className="small muted">Keep the ones you want. If something was misread, change it here first.</p></div>
            {can.length > 1 ? <Button kind="quiet" size="sm" onClick={() => change("*", { picked: !can.every((q) => q.picked) })}>{can.every((q) => q.picked) ? "Untick all" : "Tick all"}</Button> : null}
          </div>
          <div className="card card--pad stack">
          <div className="doc-choices">
            <div className="modes__row" role="group" aria-label="The numbers">
              <button type="button" className="mode" aria-pressed={view.vary} onClick={() => act("settle", () => documentApi.settle(bank, run, { vary: true }))}>New numbers for each student</button>
              <button type="button" className="mode" aria-pressed={!view.vary} onClick={() => act("settle", () => documentApi.settle(bank, run, { vary: false }))}>Numbers as printed</button>
            </div>
            <label className="row-s small"><span className="muted">In the category</span>
              <input className="input" value={category ?? view.category} onChange={(e) => setCategory(e.target.value)}
                onBlur={() => { if (category !== null && category !== view.category) void act("settle", () => documentApi.settle(bank, run, { category })).then(() => setCategory(null)); }} /></label>
          </div>
            {can.some((q) => q.answer) ? <p className="small muted">{view.vary ? "Keep the printed numbers and the document's own answers are tried in STACK too." : "The document's own answers are tried in STACK too: you'll see any that disagree with the question."}</p> : null}
            {can.map((q) => <Line key={q.id} q={q} change={change} busy={busy === q.id} />)}
          </div>
        </section>
      ) : null}
      {cannot.length ? (
        <details className="an-folded">
          <summary><span className="t-h2">A computer can't mark these ({cannot.length})</span></summary>
          <div className="card card--pad stack">{cannot.map((q) => <Line key={q.id} q={q} change={change} busy={busy === q.id} />)}</div>
        </details>
      ) : null}

      {view.running ? null : (
        <form className="row-s doc-more" onSubmit={(e) => { e.preventDefault(); if (wish.trim()) void act("more", () => documentApi.more(bank, run, wish.trim())).then(() => setWish("")); }}>
          <label className="sr-only" htmlFor="doc-more">Ask this document for other questions</label>
          <input id="doc-more" className="input" value={wish} onChange={(e) => setWish(e.target.value)} placeholder="Ask for others: five true or false on the theory, harder ones like exercise 3…" />
          <Button submit disabled={!wish.trim()} loading={busy === "more"} loadingLabel="Reading…">Find more</Button>
        </form>
      )}

      {problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
      {view.to_make && !view.making.running ? (
        <div className="an-bar card card--pad spread">
            <p className="small">They are written several at once and tried on STACK, in one draft. Your bank stays as it is until you add them.</p>
            <Button kind="primary" icon="bolt" loading={busy === "make"} loadingLabel="Starting…" onClick={() => act("make", () => documentApi.make(bank, run))}>
              {view.to_make === 1 ? "Make the question" : `Make the ${view.to_make} questions`}</Button>
        </div>
      ) : null}
    </div>
  );
}

type Change = (id: string, changes: { picked?: boolean; name?: string; text?: string; student?: string; answer?: string }) => Promise<void>;

/* One question found: keep it, and see it as it will be asked; or correct it. */
function Line({ q, change, busy }: { q: DocumentQuestion; change: Change; busy: boolean }) {
  const [draft, setDraft] = useState<{ name: string; text: string; student: string; answer: string } | null>(null);
  const [all, setAll] = useState(false);
  const long = q.text.length > 420;
  const text = long && !all ? `${q.text.slice(0, 400).replace(/\\\([^)]*$|\s+\S*$/, "")}…` : q.text;
  if (draft) {
    return (
      <form className="stack-s" onSubmit={(e) => { e.preventDefault(); void change(q.id, draft).then(() => setDraft(null)); }}>
        <label className="field"><span className="label">Name</span><input className="input" value={draft.name} onChange={(e) => setDraft({ ...draft, name: e.target.value })} /></label>
        <label className="field"><span className="label">The exercise</span>
          <textarea className="textarea" rows={Math.min(14, 3 + draft.text.split("\n").length)} value={draft.text} onChange={(e) => setDraft({ ...draft, text: e.target.value })} /></label>
        <label className="field"><span className="label">What the student enters</span><input className="input" value={draft.student} onChange={(e) => setDraft({ ...draft, student: e.target.value })} /></label>
        <label className="field"><span className="label">Its answer in the document, if any (put it right if the sheet is wrong)</span>
          <input className="input" value={draft.answer} onChange={(e) => setDraft({ ...draft, answer: e.target.value })} /></label>
        <div className="btn-group"><Button submit size="sm" kind="primary" loading={busy}>Keep the change</Button><Button size="sm" kind="quiet" onClick={() => setDraft(null)}>Cancel</Button></div>
      </form>
    );
  }
  return (
    <div className="an-row doc-line">
      <input type="checkbox" aria-label={`Make it: ${q.name}`} checked={q.picked} disabled={busy} onChange={(e) => { void change(q.id, { picked: e.target.checked }); }} />
      <div className="an-row__what">
        <span><b>{q.name}</b><span className="small muted"> · {q.place}</span></span>
        <span className="doc-text">{inline(text)}{long ? <> <Button kind="quiet" size="sm" onClick={() => setAll(!all)}>{all ? "Less" : "All of it"}</Button></> : null}</span>
        <span className="small muted">{q.fit === "yes" ? "" : `${inlineWhy(q)} `}{q.student ? <>The student enters: {inline(q.student)}</> : null}</span>
        {q.answer ? <span className="small muted">Its answer in the document: {inline(q.answer)}</span> : null}
      </div>
      <Button kind="quiet" size="sm" label={`Change ${q.name}`} onClick={() => setDraft({ name: q.name, text: q.text, student: q.student, answer: q.answer ?? "" })}>Change</Button>
    </div>
  );
}

const inlineWhy = (q: DocumentQuestion) => (q.fit === "partly" ? `Only in part${q.why ? `: ${q.why}` : ""}.` : q.why ? `${q.why[0].toUpperCase()}${q.why.slice(1)}.` : "").replace(/\.\.$/, ".");
