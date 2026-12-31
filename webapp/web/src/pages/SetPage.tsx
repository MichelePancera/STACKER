/*
 * A set of questions made together (/banks/<bank>/sets/<run>, agents/question_set.py; Michele, 2026-12-29).
 *
 * One page from the wish to the bank: the questions in a list at the side, one of them large, to be tried as a student,
 * and beside it what was asked for, with the box for the next thing. It was a list whose cards opened in place, with that
 * box fixed over their feet, and the Guide's chat beside it with a box of its own: "crowded" in ten visits out of ten
 * (evals T08, 2026-12-30). The one next step is at the top, always in the same place.
 *
 * Nothing here can't be undone: every version of a question is kept, and one left out comes back as it was.
 * Leaving the page stops nothing.
 */
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Link, useParams } from "react-router";
import { api, ApiError, setApi, type Prepared, type SetQuestion, type SetView } from "../api";
import { editHref, plural, useBankQuestions } from "../bankData";
import { inline } from "../chat/ChatPanel";
import { useScreen } from "../chat/useChat";
import { BackLink, Button, ErrorCard, Icon, IconButton, MenuButton, type MenuEntry } from "../components/ui";
import { MoodleDownload } from "../moodle/MoodleDownload";
import { StudentPreview } from "../preview/StudentPreview";
import { APP_NAME } from "../shell/appName";
import { hrefFor } from "../shell/pages";
import { AddToBank } from "../work/AddToBank";
import { forgetBankWork } from "../work/workData";
import { forgetCount } from "../work/waiting";

const AT_WORK = ["waiting", "writing", "trying"];
const isAtWork = (q: SetQuestion) => AT_WORK.includes(q.state);
const isWritten = (q: SetQuestion) => q.versions.length > 0;

/* "about 2 minutes", never a precise number nobody can keep. */
/* No countdown under two minutes: "less than a minute left" stood there while one took three attempts (T07, 2026-12-29). */
const waitWords = (seconds: number) => (seconds < 120 ? "each takes a minute or so" : `about ${Math.round(seconds / 60)} minutes for them all`);

export function SetPage() {
  const { bank = "", run = "" } = useParams();
  const [view, setView] = useState<SetView | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [problem, setProblem] = useState("");
  const [busy, setBusy] = useState("");
  const [picked, setPicked] = useState("");   // the question shown large
  const [justIt, setJustIt] = useState(false);   // the box is about that one: from the moment the person picks one, never by itself
  const { listing } = useBankQuestions(bank);
  useScreen({ page: "set", bank_name: bank, run });
  useEffect(() => { document.title = `${view?.name ?? "Questions"} · ${APP_NAME}`; }, [view?.name]);

  // An answer that was asked for before the one on screen says how the set was: it is dropped, or a change would seem undone.
  const asked = useRef(0), onScreen = useRef(0);
  const load = useCallback((fresh = false) => {
    const mine = ++asked.current;
    return setApi.view(bank, run, fresh).then((v) => { if (mine > onScreen.current) { onScreen.current = mine; setView(v); setFailure(null); } },
      (e: ApiError) => { if (mine > onScreen.current) setFailure(e); });
  }, [bank, run]);
  useEffect(() => { setView(null); setPicked(""); setJustIt(false); void load().then(() => load(true)); }, [load]);
  const running = !!view?.running;
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => { void load(); }, 1200);
    return () => window.clearInterval(timer);
  }, [running, load]);

  const act = async (what: string, go: () => Promise<SetView>) => {
    setBusy(what);
    setProblem("");
    try { const now = await go(); onScreen.current = ++asked.current; setView(now); return true; } catch (e) { setProblem(e instanceof ApiError ? e.detail : String(e)); return false; } finally { setBusy(""); }
  };

  // The first one that can be tried is shown by itself, and stays: another ready meanwhile doesn't take its place.
  const gone = !view?.questions.some((q) => q.id === picked && !q.out);
  const firstReady = view?.questions.find((q) => !q.out && isWritten(q))?.id ?? "";
  useEffect(() => { if (gone) { setPicked(firstReady); setJustIt(false); } }, [gone, firstReady]);

  if (failure && !view) {
    return (
      <div className="page page--narrow stack-l">
        <BackLink to={hrefFor("questions", { bank })} label="Questions" />
        <ErrorCard title="We couldn't open these questions." safe={failure.detail} actions={<Button onClick={() => { void load(); }}>Try again</Button>} />
      </div>
    );
  }
  if (!view) return <div className="page"><p className="muted" role="status">Opening the questions…</p></div>;

  const inSet = view.questions.filter((q) => !q.out);
  const out = view.questions.filter((q) => q.out);
  const written = inSet.filter(isWritten);
  const listed = inSet.filter((q) => !isWritten(q) && !isAtWork(q));
  const failed = listed.filter((q) => q.state === "failed");
  const working = inSet.filter(isAtWork);
  const refused = inSet.find((q) => q.again);
  const ready = written.filter((q) => !isAtWork(q));   // one being changed isn't, though it is written
  const thinking = view.talk.some((t) => t.state === "thinking");
  // In the bank as it is now: added from here, or from another page (then the bank's list says it).
  const isIn = (q: SetQuestion) => q.in_bank === q.now || (!q.in_bank && !!listing?.questions.some((one) => one.path === q.file));
  const notIn = written.filter((q) => !isIn(q));
  const toAdd = notIn.filter((q) => !q.alone);   // one in a draft of its own has its own button
  const own = notIn.filter((q) => q.alone).map((q) => q.alone!);
  const shown = inSet.find((q) => q.id === picked) ?? inSet.find(isAtWork) ?? inSet[0];
  const planning = !written.length && !working.length;   // only a list so far, to be read whole and corrected
  const files = written.map((q) => q.file);
  // The exam they asked for, when these complete one (T45, 2026-12-30: three messages to the Guide to get it made).
  const quiz = view.quiz?.questions?.length && view.quiz.questions.every(Boolean) ? view.quiz : null;

  const move = (q: SetQuestion, by: number) => {
    const ids = inSet.map((one) => one.id);
    const at = ids.indexOf(q.id);
    ids.splice(at, 1);
    ids.splice(at + by, 0, q.id);
    void act("order", () => setApi.order(bank, run, ids));
  };

  const step = !inSet.length || thinking ? null : planning || (listed.length > 0 && !working.length) ? (
    <Button kind={written.length ? "secondary" : "primary"} icon="bolt" loading={busy === "write"} loadingLabel="Starting…" onClick={() => act("write", () => setApi.write(bank, run))}>
      {failed.length ? `Try ${failed.length === 1 ? "it" : `the ${failed.length}`} again` : listed.length === 1 ? "Write the question" : `Write the ${listed.length} questions`}</Button>
  ) : null;

  return (
    <div className="page set-page">
      <header className="set-head">
        <div className="set-head__name">
          <BackLink to={hrefFor("questions", { bank })} label="Questions" />
          <h1 className="t-h2">{view.name}</h1>
          <span className="muted small">{[inSet.length ? plural(inSet.length, "question") : "", view.quiz?.questions?.length ? `for the quiz “${view.quiz.name || view.name}”: add them to your bank, then make it` : "", view.cost_usd >= 0.005 ? `AI cost so far $${view.cost_usd.toFixed(2)}` : ""].filter(Boolean).join(" · ")}</span>
        </div>
        <div className="btn-group">
          {written.some((q) => !q.tried) && !working.length ? (
            <Button kind="quiet" size="sm" icon="user" title="Two AI students try each question: right answers written in other ways, and the usual mistakes"
              onClick={() => act("try", () => setApi.tryThem(bank, run, "*"))}>Have practice students try them</Button>
          ) : null}
          {written.length ? <MoodleDownload target={{ kind: "questions", bank, paths: files, branch: toAdd.length ? view.branch : undefined, drafts: own }} size="sm" kind="quiet"
            label={files.length > 1 ? (files.length < inSet.length ? `Download the ${files.length} written, for Moodle` : "Download all for Moodle") : undefined} /> : null}
          {view.running && !view.stopping ? <Button kind="stop" size="sm" icon="stop" loading={busy === "stop"} loadingLabel="Stopping…" onClick={() => act("stop", () => setApi.stop(bank, run))}>Stop</Button> : null}
          {step}
          {toAdd.length ? (
            <AddToBank target={{ kind: "draft", bank, branch: view.branch }} titles={toAdd.map((q) => q.name)} share={{ bank, paths: toAdd.map((q) => q.file) }}
              label={toAdd.length === 1 ? "Add it to bank" : written.length < inSet.length ? `Add the ${toAdd.length} written to bank` : notIn.length < written.length || own.length ? `Add the other ${toAdd.length} to bank` : `Add all ${toAdd.length} to bank`} disabled={working.length ? "When they are all written" : undefined}
              onDone={() => { void act("added", () => setApi.added(bank, run)); forgetBankWork(bank); forgetCount(bank); }} />
          ) : written.length && !working.length && !notIn.length ? (
            <><span className="small muted"><Icon name="check" /> In your bank.</span>
              {quiz ? <Button kind="primary" to={hrefFor("new_quiz", { bank }, { questions: quiz.questions!.join(","), name: quiz.name || view.name, marks: quiz.marks!.join(","), grade: String(quiz.grade) })}>
                {`Make the quiz: ${quiz.questions!.length} questions`}</Button>
                : <Button kind="primary" to={hrefFor("new_quiz", { bank }, { questions: files.join(","), name: view.name })}>Make a quiz of them</Button>}</>
          ) : null}
        </div>
      </header>

      <div className={`set-board${planning ? " is-planning" : ""}`}>
        <div className="set-side">
          <div role="status" className="stack-s">
            {thinking && !inSet.length ? <p className="row-s"><span className="pulse pulse--live" aria-hidden="true" /><span>Choosing the questions, up to a minute: each is listed here as it is chosen.</span></p> : null}
            {working.length ? (
              <>
                <p className="small"><b>{ready.length ? `${ready.length} of ${inSet.length} ready` : `Writing ${plural(working.length, "question")}`}</b>
                  <span className="muted">{view.stopping ? " · stopping: what is being written is finished first" : ` · ${waitWords(view.wait_s)}. You can leave this page.`}</span></p>
                <div className="doc-bar" aria-hidden="true"><span style={{ width: `${Math.max(4, Math.round((100 * ready.length) / Math.max(1, inSet.length)))}%` }} /></div>
              </>
            ) : null}
            {/* A change STACK refused was a small "see why" in the chat, found a day later (T08, 2026-12-30). */}
            {refused && !working.length && !thinking ? (
              <p className="small field-error"><Icon name="alert" /><span>{`Your change to question ${inSet.indexOf(refused) + 1} wasn't made: STACK didn't accept it. `}
                {refused === shown ? null : <button type="button" className="link-btn" onClick={() => { setPicked(refused.id); setJustIt(true); }}>See why</button>}</span></p>
            ) : null}
          </div>
          {!inSet.length && view.listing.length ? <ol className="set-list">{view.listing.map((name) => <li key={name} className="set-item"><b>{inline(name)}</b></li>)}</ol> : null}
          {inSet.length ? (
            <ol className="set-list" aria-label="The questions">
              {inSet.map((q, n) => planning ? (
                <li key={q.id} className="card card--pad"><Question q={q} n={n + 1} of={inSet.length} bank={bank} run={run} busy={busy} act={act} move={(by) => move(q, by)} inBank={false} add={null} planned /></li>
              ) : (
                <li key={q.id}><button type="button" className="set-item" data-explain="A question here" aria-current={q === shown || undefined} onClick={() => { setPicked(q.id); setJustIt(true); }}>
                  <span className="set-item__n" aria-hidden="true">{n + 1}</span>
                  <span className="set-item__what"><b>{inline(q.name)}</b><State q={q} inBank={isWritten(q) && isIn(q)} /></span></button></li>
              ))}
            </ol>
          ) : null}
          {out.length ? (
            <details className="an-folded">
              <summary>Left out ({out.length})</summary>
              <ul className="set-out">{out.map((q) => <li key={q.id} className="spread"><span>{inline(q.name)}</span>
                <Button size="sm" kind="quiet" loading={busy === `out ${q.id}`} loadingLabel="Putting it back…" onClick={() => act(`out ${q.id}`, () => setApi.out(bank, run, q.id, false))}>Put it back</Button></li>)}</ul>
            </details>
          ) : null}
        </div>

        {shown && !planning ? (
          <section className="card card--pad set-one" aria-label="The question">
            <Question key={shown.id} q={shown} n={inSet.indexOf(shown) + 1} of={inSet.length} bank={bank} run={run} busy={busy} act={act} move={(by) => move(shown, by)}
              inBank={isWritten(shown) && isIn(shown)} add={!notIn.includes(shown) || (notIn.length < 2 && !shown.alone) ? null : (
                <AddToBank target={{ kind: "draft", bank, branch: shown.alone || view.branch, own: () => setApi.alone(bank, run, shown.id).then((now) => { setView(now); return now.questions.find((one) => one.id === shown.id)?.alone || now.branch; }) }}
                  titles={[shown.name]} share={{ bank, paths: [shown.file] }} kind="secondary" size="sm" label="Add only this one to bank" disabled={isAtWork(shown) ? "When it is done" : undefined}
                  onDone={() => { void act("added", () => setApi.added(bank, run, shown.id)); forgetBankWork(bank); forgetCount(bank); }} />)} />
          </section>
        ) : null}

        <aside className="card set-talk" aria-label="Say what should change">
          <Said talk={view.talk} pick={(n) => { const q = inSet[n - 1]; if (q) { setPicked(q.id); setJustIt(true); } }} />
          {problem ? <p className="field-error small" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
          <Box about={justIt && !planning ? shown : undefined} number={shown ? inSet.indexOf(shown) + 1 : 0} choose={shown && !planning && inSet.length > 1 ? setJustIt : undefined}
            any={inSet.length > 0} sending={busy === "say"} send={(words) => act("say", () => setApi.say(bank, run, words, justIt && !planning && shown ? shown.id : ""))} />
        </aside>
      </div>
    </div>
  );
}

/* Where a question is, in a few words under its name in the list; nothing for one that is simply ready. */
function State({ q, inBank }: { q: SetQuestion; inBank: boolean }) {
  const doubts = q.findings.filter((f) => f.about === "marking").length;
  if (isAtWork(q)) {
    return q.state === "waiting" ? <span className="small muted">Waiting its turn</span>
      : <span className="small set-item__now"><span className="pulse pulse--live" aria-hidden="true" />{q.state === "trying" ? "Being tried" : isWritten(q) ? "Changing it" : "Being written"}</span>;
  }
  if (!isWritten(q)) return <span className={q.state === "failed" ? "small set-item__bad" : "small muted"}>{q.state === "failed" ? "Not written: see why" : "Not written yet"}</span>;
  if (q.again) return <span className="small set-item__bad">Your change wasn't made</span>;
  if (doubts) return <span className="small set-item__look">{doubts === 1 ? "A mark" : `${doubts} marks`} to look at</span>;
  if ((q.said && !q.calm) || q.notes.length) return <span className="small set-item__look">Something to look at</span>;
  return inBank ? <span className="small muted">In your bank</span> : null;
}

/* One question with all that can be done to it. `planned`: still a line of the list to be agreed. */
function Question({ q, n, of, bank, run, busy, act, move, inBank, add, planned }: {
  q: SetQuestion; n: number; of: number; bank: string; run: string; busy: string; act: (what: string, go: () => Promise<SetView>) => Promise<boolean>;
  move: (by: number) => void; inBank: boolean; add: ReactNode; planned?: boolean;
}) {
  const [mine, setMine] = useState<{ name: string; asks: string } | null>(null);
  const working = isAtWork(q);
  const before = q.versions[q.now - 1]?.from ?? 0;   // the version this one was made from; none for the first
  const items: MenuEntry[] = [
    ...(n > 1 ? [{ text: "Move up", icon: "up", onSelect: () => move(-1) }] : []),
    ...(n === of ? [] : [{ text: "Move down", icon: "down", onSelect: () => move(1) }]),
    ...(isWritten(q) || working ? [] : [{ text: "Change what it asks", icon: "edit", onSelect: () => setMine({ name: q.name, asks: q.asks }) }]),
    ...(working ? [] : ["sep" as const, { text: "Leave it out", icon: "x", onSelect: () => { void act(`out ${q.id}`, () => setApi.out(bank, run, q.id, true)); } }]),
  ];
  if (mine) {
    return (
      <form className="stack-s" onSubmit={(e) => { e.preventDefault(); void act(q.id, () => setApi.describe(bank, run, q.id, mine.name, mine.asks)).then((ok) => { if (ok) setMine(null); }); }}>
        <label className="field"><span className="label">Name</span><input className="input" value={mine.name} onChange={(e) => setMine({ ...mine, name: e.target.value })} /></label>
        <label className="field"><span className="label">What it asks</span>
          <textarea className="textarea" rows={4} value={mine.asks} onChange={(e) => setMine({ ...mine, asks: e.target.value })} /></label>
        <div className="btn-group"><Button submit size="sm" kind="primary" loading={busy === q.id}>Keep the change</Button><Button size="sm" kind="quiet" onClick={() => setMine(null)}>Cancel</Button></div>
      </form>
    );
  }
  return (
    <div className="stack-s">
      <div className="set-one__head">
        <span className="set-one__n">{planned ? n : `${n} of ${of}`}</span>
        <h2 className="set-one__name">{inline(q.name)}</h2>
        {inBank && !working ? <span className="small muted row-s"><Icon name="check" /><span>In your bank</span></span> : null}
        {busy === `out ${q.id}` ? <span className="small muted row-s" role="status"><span className="spinner" aria-hidden="true" /><span>Leaving it out…</span></span> : null}
        {before && !working ? <Button size="sm" kind="quiet" icon="undo" loading={busy === `back ${q.id} ${before}`} loadingLabel="Putting it back…" title="Puts this question back as it was before"
          onClick={() => act(`back ${q.id} ${before}`, () => setApi.back(bank, run, q.id, before))}>Undo the last change</Button> : null}
        {items.length ? <MenuButton id={`set-${q.id}`} right items={items} button={(open, set) => <IconButton icon="more" label={`More for ${q.name}`} expanded={open} onClick={set} />} /> : null}
      </div>
      {working ? <p className="small row-s" role="status">{q.state === "waiting" ? <span className="an-dot" aria-hidden="true" /> : <span className="pulse pulse--live" aria-hidden="true" />}
        <span>{q.state === "waiting" ? "Waiting its turn" : q.said || (isWritten(q) ? "Changing it" : "Starting")}</span></p> : null}
      {!working && q.said ? <div className={q.calm ? "small set-note" : "small field-error"}><Icon name={q.calm ? "info" : "alert"} /><span>{q.said}
        {q.detail ? <details className="set-detail"><summary>What STACK said</summary><span>{q.detail}</span></details> : null}</span>
        {q.again ? <Button size="sm" loading={busy === `again ${q.id}`} loadingLabel="Starting…" onClick={() => act(`again ${q.id}`, () => setApi.again(bank, run, q.id))}>Try again</Button> : null}</div> : null}
      {!working ? q.notes.map((note) => <span className="small set-note" key={note}><Icon name="info" /><span>{inline(note)}.</span></span>) : null}
      {!working && !q.findings.length && q.notes.some((note) => /^Look at its marking:|full marks on some variant/.test(note))
        ? <div className="btn-group"><Button size="sm" loading={busy === "mend"} loadingLabel="Starting…" onClick={() => act("mend", () => setApi.mend(bank, run, q.id))}>Put it right</Button>
          <Button size="sm" kind="quiet" loading={busy === `fine ${q.id}`} onClick={() => act(`fine ${q.id}`, () => setApi.fine(bank, run, q.id))}>It's fine as it is</Button></div> : null}
      {isWritten(q) ? <Opened q={q} bank={bank} run={run} busy={busy} act={act} add={add} />
        : <>{q.look ? <div className="set-look">{inline(q.look)}
          <span className="small muted">As it is being written: the letters become each student's numbers.</span></div> : null}<p className={planned ? "small muted" : "muted"}>{planned ? "" : "It asks: "}{inline(q.asks)}</p></>}
    </div>
  );
}

function Opened({ q, bank, run, busy, act, add }: { add: ReactNode; q: SetQuestion; bank: string; run: string; busy: string; act: (what: string, go: () => Promise<SetView>) => Promise<boolean> }) {
  const [prepared, setPrepared] = useState<Prepared | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [round, setRound] = useState(0);
  useEffect(() => {
    let live = true;
    setError(null);
    setApi.question(bank, run, q.id, q.now).then((r) => api.prepareXml(r.xml)).then((p) => { if (live) setPrepared(p); }, (e: ApiError) => { if (live) setError(e); });
    return () => { live = false; };
  }, [bank, run, q.id, q.now, round]);
  const again = () => setRound((r) => r + 1);
  const now = q.versions[q.now - 1];
  const still = isAtWork(q);
  const smaller = q.findings.filter((f) => f.about !== "marking");
  return (
    <div className="stack-s">
      <StudentPreview prepared={prepared} error={error} onRetry={again} onExpired={again} versionKey={`${run}:${q.id}:${q.now}`} typedKey={`${run}:${q.id}`} inPlace proof={!still} />
      {now?.others?.length ? <p className="small muted">The numbers change with each student. Others get {now.others.map((one, i) => <span key={i}>{i ? ", " : ""}{inline(one)}</span>)}.</p> : null}
      {q.tried && !q.findings.length ? <p className="small row-s"><Icon name="check" /><span>The practice students tried it and found nothing wrong.</span></p> : null}
      {q.findings.length ? (
        <div className="stack-s set-found">
          <div className="spread"><b className="small">What the practice students say. They can be wrong: you decide.</b>
            <span className="btn-group"><Button size="sm" disabled={still} onClick={() => act("mend", () => setApi.mend(bank, run, q.id))}>Put it right</Button>
              <Button size="sm" kind="quiet" disabled={still} onClick={() => act(`fine ${q.id}`, () => setApi.fine(bank, run, q.id))}>It's fine as it is</Button></span></div>
          {/* A doubted mark is what matters; five remarks on one feedback line hid it (a real set, 2026-12-29). */}
          <Found list={q.findings.filter((f) => f.about === "marking")} />
          {smaller.length ? (
            <details className="small" open={smaller.length === q.findings.length && smaller.length < 3}>
              <summary>{`${smaller.length === q.findings.length ? "No mark doubted. " : ""}${plural(smaller.length, "smaller remark")}, on the feedback or how it shows`}</summary>
              <Found list={smaller} />
            </details>
          ) : null}
        </div>
      ) : null}
      <div className="spread">
        <span className="row-s"><Link className="small" to={editHref(bank, q.file)}>Edit it by hand</Link>{add}</span>
        {q.versions.length > 1 ? (
          <details className="small set-versions">
            <summary>{q.versions.length} versions{now ? `, this is ${q.now === q.versions.length ? "the last" : `number ${q.now}`}` : ""}</summary>
            <ol reversed>{[...q.versions].reverse().map((v) => (
              <li key={v.n} value={v.n}>
                <div className="spread"><span>{inline(v.what)}</span>
                  {v.n === q.now ? <span className="muted">This one</span>
                    : <Button size="sm" kind="quiet" disabled={still} loading={busy === `back ${q.id} ${v.n}`} loadingLabel="Putting it back…" label={`Go back to version ${v.n}`}
                        onClick={() => act(`back ${q.id} ${v.n}`, () => setApi.back(bank, run, q.id, v.n))}>Go back to it</Button>}</div>
                {v.changed ? <details><summary>What changed</summary><pre className="an-diff">{v.changed.split("\n").filter((l) => /^[+-](?![+-]{2})/.test(l)).map((line, i) => (
                  <span key={i} className={line.startsWith("+") ? "is-added" : "is-gone"}>{line}{"\n"}</span>))}</pre></details> : null}
              </li>
            ))}</ol>
          </details>
        ) : null}
      </div>
    </div>
  );
}

function Found({ list }: { list: SetQuestion["findings"] }) {
  return list.length ? (
    <ul className="small">{list.map((f) => (
      <li key={f.number}>{Object.entries(f.answers).map(([box, typed]) => <span key={box}><code className="an-typed">{typed}</code> </span>)}{inline(f.what_happened)} {inline(f.why_wrong)}</li>
    ))}</ul>
  ) : null;
}

/* What really came of it, read from the questions: the answer above is written before the work is done. */
const CAME = { working: "being worked on", done: "done", same: "nothing to change", failed: "not done: see why" };

/* All that was asked, as a conversation: each request stands with its own state until it is done. */
function Said({ talk, pick }: { talk: SetView["talk"]; pick: (number: number) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const last = talk[talk.length - 1];
  useEffect(() => { box.current?.scrollTo({ top: box.current.scrollHeight }); }, [talk.length, last?.answer, last?.came?.length]);
  if (!talk.length) return null;
  return (
    <div className="set-said" ref={box} role="log" aria-label="What you asked" tabIndex={0}>
      {talk.map((t, n) => (
        <div key={n} className="small set-turn">
          <p className="set-you"><span className="sr-only">You: </span>{t.you}</p>
          {t.state === "thinking" ? <p className="row-s"><span className="pulse pulse--live" aria-hidden="true" /><span>Reading it, up to a minute…</span></p>
            : t.state === "failed" ? <p className="field-error"><Icon name="alert" /><span>{t.answer}</span></p> : <p className="set-answer">{inline(t.answer || "Done.")}</p>}
          {t.taken_out?.length ? <p className="set-came"><span><Icon name="x" />Taken out: {t.taken_out.map((name, i) => <b key={i}>{i ? ", " : ""}{inline(name)}</b>)}</span></p> : null}
          {t.came?.length ? <p className="set-came">{t.came.map((c) => <span key={`${c.what} ${c.numbers[0]}`} className={`set-came__${c.what}`}>
            {c.what === "working" ? <span className="pulse pulse--live" aria-hidden="true" /> : <Icon name={c.what === "failed" ? "alert" : "check"} />}
            <span>{c.numbers.length === 1 ? "Question" : "Questions"} {c.numbers.map((number, i) => <span key={number}>{i ? ", " : ""}<button type="button" className="linklike" data-explain="A question here" onClick={() => pick(number)}>{number}</button></span>)}: {CAME[c.what]}{c.changed?.length ? ` (${c.changed.join(", ")})` : ""}</span></span>)}</p> : null}
        </div>
      ))}
    </div>
  );
}

/* The one box: of the question they picked, or of all. `choose`: there is a choice. */
function Box({ about, number, choose, any, sending, send }: {
  about?: SetQuestion; number: number; choose?: (justIt: boolean) => void; any: boolean; sending: boolean; send: (words: string) => Promise<boolean>;
}) {
  const [words, setWords] = useState("");
  const box = useRef<HTMLTextAreaElement>(null);
  const go = () => { const said = words.trim(); if (said && !sending) void send(said).then((ok) => { if (ok) { setWords(""); box.current?.focus(); } }); };
  return (
    <form className="set-box" onSubmit={(e) => { e.preventDefault(); go(); }}>
      {choose ? <div className="row-s" role="radiogroup" aria-label="What it is about">
        <button type="button" className="mode" role="radio" aria-checked={!about} onClick={() => choose(false)}>All the questions</button>
        <button type="button" className="mode" role="radio" aria-checked={!!about} data-explain="Only this question" onClick={() => choose(true)}>Question {number}</button></div> : null}
      <label className="sr-only" htmlFor="set-say">{about ? `What to change in question ${number}` : "What to change in the questions"}</label>
      <textarea id="set-say" ref={box} className="textarea" rows={3} value={words} onChange={(e) => setWords(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); go(); } }}
        placeholder={about ? "Change something in it, or ask: easier numbers, a hint, why is this wrong?" : any ? "Change something, or ask: all shorter, question 2 harder, two more on…" : "Which questions do you want?"} />
      <Button submit icon="send" loading={sending} loadingLabel="Sending…" disabled={!words.trim()}>{any ? "Send" : "Make them"}</Button>
    </form>
  );
}
