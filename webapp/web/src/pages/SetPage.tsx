/*
 * A set of questions made together (/banks/<bank>/sets/<run>, agents/question_set.py; Michele, 2026-12-29).
 *
 * One page from the wish to the bank. The questions stand in a list and are written there, a few at once; each shows its
 * text, so the set is read from top to bottom, and opens in place to be tried as a student. One box at the foot takes anything the person wants to say: of the question they
 * opened, or of all of them. It stays in sight, with the one next step beside it, so there is nowhere else to look.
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
  const [open, setOpen] = useState("");   // the question open to be tried, which is also the one the box is about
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
  useEffect(() => { setView(null); setOpen(""); void load().then(() => load(true)); }, [load]);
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

  if (failure && !view) {
    return (
      <div className="page page--narrow stack-l">
        <BackLink to={hrefFor("questions", { bank })} label="Questions" />
        <ErrorCard title="We couldn't open these questions." safe={failure.detail} actions={<Button onClick={() => { void load(); }}>Try again</Button>} />
      </div>
    );
  }
  if (!view) return <div className="page page--narrow"><p className="muted" role="status">Opening the questions…</p></div>;

  const inSet = view.questions.filter((q) => !q.out);
  const out = view.questions.filter((q) => q.out);
  const written = inSet.filter(isWritten);
  const listed = inSet.filter((q) => !isWritten(q) && !isAtWork(q));
  const failed = listed.filter((q) => q.state === "failed");
  const working = inSet.filter(isAtWork);
  const ready = written.filter((q) => !isAtWork(q));   // one being changed isn't, though it is written
  const thinking = view.talk.some((t) => t.state === "thinking");
  // In the bank as it is now: added from here, or from another page (then the bank's list says it).
  const isIn = (q: SetQuestion) => q.in_bank === q.now || (!q.in_bank && !!listing?.questions.some((one) => one.path === q.file));
  const notIn = written.filter((q) => !isIn(q));
  const toAdd = notIn.filter((q) => !q.alone);   // one in a draft of its own has its own button
  const own = notIn.filter((q) => q.alone).map((q) => q.alone!);
  const about = inSet.find((q) => q.id === open);
  const files = written.map((q) => q.file);

  const move = (q: SetQuestion, by: number) => {
    const ids = inSet.map((one) => one.id);
    const at = ids.indexOf(q.id);
    ids.splice(at, 1);
    ids.splice(at + by, 0, q.id);
    void act("order", () => setApi.order(bank, run, ids));
  };

  return (
    <div className="page page--narrow stack-l set-page">
      <BackLink to={hrefFor("questions", { bank })} label="Questions" />
      <div className="spread">
        <div>
          <h1 className="t-h1">{view.name}</h1>
          <p className="muted small">{[inSet.length ? plural(inSet.length, "question") : "", view.cost_usd >= 0.005 ? `AI cost so far $${view.cost_usd.toFixed(2)}` : ""].filter(Boolean).join(" · ")}</p>
        </div>
        {view.running && !view.stopping ? <Button kind="stop" size="sm" icon="stop" loading={busy === "stop"} loadingLabel="Stopping…" onClick={() => act("stop", () => setApi.stop(bank, run))}>Stop</Button> : null}
      </div>

      <div role="status" className="stack-s">
        {thinking && !inSet.length ? <p className="row-s"><span className="pulse pulse--live" aria-hidden="true" /><span>Choosing the questions, up to a minute: each is listed here as it is chosen.</span></p> : null}
        {working.length ? (
          <>
            <p className="row-s"><span className="pulse pulse--live" aria-hidden="true" />
              <span>{view.stopping ? `Stopping: ${working.length === 1 ? "the one" : "the ones"} being written ${working.length === 1 ? "is" : "are"} finished first.` : `${ready.length ? `${ready.length} of ${inSet.length} ready` : `Writing ${plural(working.length, "question")}`}, ${waitWords(view.wait_s)}.`} {view.stopping ? "" : ready.length ? "Try the ones that are ready." : "You can leave this page: they go on."}</span></p>
            <div className="doc-bar" aria-hidden="true"><span style={{ width: `${Math.max(4, Math.round((100 * ready.length) / Math.max(1, inSet.length)))}%` }} /></div>
          </>
        ) : null}
      </div>
      {!inSet.length && view.listing.length ? <ol className="set-list">{view.listing.map((name) => <li key={name} className="card card--pad doc-line"><b>{inline(name)}</b></li>)}</ol> : null}

      {inSet.length ? (
        <ol className="set-list" aria-label="The questions">
          {inSet.map((q, n) => (
            <One key={q.id} q={q} n={n + 1} last={n === inSet.length - 1} bank={bank} run={run} busy={busy} act={act} opened={open === q.id && isWritten(q)}
              alone={notIn.includes(q) && notIn.length > 1 || !!q.alone && notIn.includes(q)} inBank={notIn.length > 0 && isWritten(q) && isIn(q)} branch={view.branch} show={setView}
              toggle={() => setOpen(open === q.id ? "" : q.id)} move={(by) => move(q, by)} />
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

      <div className="an-bar card card--pad stack-s set-foot">
        <Said talk={view.talk} />
        {problem ? <p className="field-error small" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
        <Box about={about} number={about ? inSet.indexOf(about) + 1 : 0} forget={() => setOpen("")} any={inSet.length > 0} sending={busy === "say"}
          send={(words) => act("say", () => setApi.say(bank, run, words, about?.id ?? ""))} />
        {inSet.length && !thinking ? (
          <div className="spread">
            <div className="btn-group">
              {written.length && !working.length ? (
                <Button kind="quiet" size="sm" icon="user" disabled={!written.some((q) => !q.tried)} title="Two AI students try each question: right answers written in other ways, and the usual mistakes"
                  onClick={() => act("try", () => setApi.tryThem(bank, run, "*"))}>{written.some((q) => !q.tried) ? "Have practice students try them" : "Tried by practice students"}</Button>
              ) : null}
              {written.length ? <MoodleDownload target={{ kind: "questions", bank, paths: files, branch: toAdd.length ? view.branch : undefined, drafts: own }} size="sm" kind="quiet"
                label={files.length > 1 ? (files.length < inSet.length ? `Download the ${files.length} written, for Moodle` : "Download all for Moodle") : undefined} /> : null}
            </div>
            {listed.length && !working.length ? (
              <Button kind={written.length ? "secondary" : "primary"} icon="bolt" loading={busy === "write"} loadingLabel="Starting…" onClick={() => act("write", () => setApi.write(bank, run))}>
                {failed.length ? `Try ${failed.length === 1 ? "it" : `the ${failed.length}`} again` : listed.length === 1 ? "Write the question" : `Write the ${listed.length} questions`}</Button>
            ) : null}
            {toAdd.length ? (
              <AddToBank target={{ kind: "draft", bank, branch: view.branch }} titles={toAdd.map((q) => q.name)} share={{ bank, paths: toAdd.map((q) => q.file) }}
                label={toAdd.length === 1 ? "Add it to bank" : written.length < inSet.length ? `Add the ${toAdd.length} written to bank` : notIn.length < written.length || own.length ? `Add the other ${toAdd.length} to bank` : `Add all ${toAdd.length} to bank`} disabled={working.length ? "When they are all written" : undefined}
                onDone={() => { void act("added", () => setApi.added(bank, run)); forgetBankWork(bank); }} />
            ) : written.length && !working.length && !notIn.length ? (
              <span className="row-s"><span className="small muted"><Icon name="check" /> In your bank.</span>
                <Button kind="primary" to={hrefFor("new_quiz", { bank }, { questions: files.join(","), name: view.name })}>Make a quiz of them</Button></span>
            ) : null}
          </div>
        ) : null}
      </div>
    </div>
  );
}

/* One question: what it asks, where it is, and, opened, the question itself with all that can be done to it. */
function One({ q, n, last, bank, run, busy, act, opened, toggle, move, alone, inBank, branch, show }: {
  q: SetQuestion; n: number; last: boolean; bank: string; run: string; busy: string;
  act: (what: string, go: () => Promise<SetView>) => Promise<boolean>; opened: boolean; toggle: () => void; move: (by: number) => void;
  alone: boolean; inBank: boolean; branch: string; show: (now: SetView) => void;   // alone: it can go in by itself. inBank: said on its card, others not being in
}) {
  const [mine, setMine] = useState<{ name: string; asks: string } | null>(null);
  const working = isAtWork(q);
  const before = q.versions[q.now - 1]?.from ?? 0;   // the version this one was made from; none for the first
  const doubts = q.findings.filter((f) => f.about === "marking").length;
  const items: MenuEntry[] = [
    ...(n > 1 ? [{ text: "Move up", icon: "up", onSelect: () => move(-1) }] : []),
    ...(last ? [] : [{ text: "Move down", icon: "down", onSelect: () => move(1) }]),
    ...(isWritten(q) || working ? [] : [{ text: "Change what it asks", icon: "edit", onSelect: () => setMine({ name: q.name, asks: q.asks }) }]),
    ...(before && !working ? [{ text: "Undo the last change", icon: "undo", onSelect: () => { void act(`back ${q.id} ${before}`, () => setApi.back(bank, run, q.id, before)); } }] : []),
    ...(working ? [] : ["sep" as const, { text: "Leave it out", icon: "x", onSelect: () => { void act(`out ${q.id}`, () => setApi.out(bank, run, q.id, true)); } }]),
  ];
  if (mine) {
    return (
      <li className="card card--pad">
        <form className="stack-s" onSubmit={(e) => { e.preventDefault(); void act(q.id, () => setApi.describe(bank, run, q.id, mine.name, mine.asks)).then((ok) => { if (ok) setMine(null); }); }}>
          <label className="field"><span className="label">Name</span><input className="input" value={mine.name} onChange={(e) => setMine({ ...mine, name: e.target.value })} /></label>
          <label className="field"><span className="label">What it asks</span>
            <textarea className="textarea" rows={4} value={mine.asks} onChange={(e) => setMine({ ...mine, asks: e.target.value })} /></label>
          <div className="btn-group"><Button submit size="sm" kind="primary" loading={busy === q.id}>Keep the change</Button><Button size="sm" kind="quiet" onClick={() => setMine(null)}>Cancel</Button></div>
        </form>
      </li>
    );
  }
  return (
    <li className={`card card--pad set-one doc-line${opened ? " is-open" : ""}`}>
      <div className="an-row">
        <span className="set-one__n" aria-hidden="true">{n}</span>
        <div className="an-row__what">
          <h2 className="set-one__name">{isWritten(q) ? <button type="button" className="linklike" data-explain="A question here" aria-expanded={opened} onClick={toggle}>{inline(q.name)}</button> : inline(q.name)}</h2>
          {!isWritten(q) ? <span className="small muted">{inline(q.asks)}</span> : opened ? null : <span className="doc-text">{inline(q.text || q.asks)}</span>}
          {working ? <span className="small row-s" role="status">{q.state === "waiting" ? <span className="an-dot" aria-hidden="true" /> : <span className="pulse pulse--live" aria-hidden="true" />}
            <span>{q.state === "waiting" ? "Waiting its turn" : q.said || (isWritten(q) ? "Changing it" : "Starting")}</span></span> : null}
          {q.look && !opened ? <span className="set-look">{inline(q.look)}</span> : null}
          {!working && q.said ? <span className={q.calm ? "small set-note" : "small field-error"}><Icon name={q.calm ? "info" : "alert"} /><span>{q.said}
            {q.detail ? <details className="set-detail"><summary>What STACK said</summary><span>{q.detail}</span></details> : null}</span>
            {q.again ? <Button size="sm" loading={busy === `again ${q.id}`} loadingLabel="Starting…" onClick={() => act(`again ${q.id}`, () => setApi.again(bank, run, q.id))}>Try again</Button> : null}</span> : null}
          {!working ? q.notes.map((note) => <span className="small set-note" key={note}><Icon name="info" /><span>{inline(note)}.</span></span>) : null}
          {inBank && !working ? <span className="small muted row-s"><Icon name="check" /><span>In your bank</span></span> : null}
          {q.alone && alone && !opened && !working ? <span className="small set-note"><Icon name="info" /><span>Not in your bank yet: open it to add it by itself.</span></span> : null}
          {doubts && !opened && !working ? <span className="small set-note"><Icon name="info" /><span>The practice students doubt {doubts === 1 ? "a mark" : `${doubts} marks`}: open it to see.</span></span> : null}
        </div>
        {isWritten(q) ? <Button kind="quiet" size="sm" expanded={opened} label={`${opened ? "Close" : "Try"} ${q.name}`} onClick={toggle}>{opened ? "Close" : "Try it"}</Button> : null}
        {items.length ? <MenuButton id={`set-${q.id}`} right items={items} button={(open, set) => <IconButton icon="more" label={`More for ${q.name}`} expanded={open} onClick={set} />} /> : null}
      </div>
      {opened ? <Opened q={q} bank={bank} run={run} busy={busy} act={act} add={!alone ? null : (
        <AddToBank target={{ kind: "draft", bank, branch: q.alone || branch, own: () => setApi.alone(bank, run, q.id).then((now) => { show(now); return now.questions.find((one) => one.id === q.id)?.alone || now.branch; }) }}
          titles={[q.name]} share={{ bank, paths: [q.file] }} kind="secondary" size="sm" label="Add only this one to bank" disabled={working ? "When it is done" : undefined}
          onDone={() => { void act("added", () => setApi.added(bank, run, q.id)); forgetBankWork(bank); }} />)} /> : null}
    </li>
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
    <div className="stack-s set-opened">
      <StudentPreview prepared={prepared} error={error} onRetry={again} onExpired={again} versionKey={`${run}:${q.id}:${q.now}`} typedKey={`${run}:${q.id}`} inPlace />
      {q.tried && !q.findings.length ? <p className="small row-s"><Icon name="check" /><span>The practice students tried it and found nothing wrong.</span></p> : null}
      {q.findings.length ? (
        <div className="stack-s set-found">
          <div className="spread"><b className="small">What the practice students say. They can be wrong: you decide.</b>
            <Button size="sm" disabled={still} onClick={() => act("mend", () => setApi.mend(bank, run, q.id))}>Put it right</Button></div>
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

/* What was said last, and what came of it; the rest is one click away. */
/* What really came of it, read from the questions: the answer above is written before the work is done. */
function cameWords(what: string, numbers: number[]): string {
  const which = `${numbers.length === 1 ? "Question" : "Questions"} ${numbers.join(", ")}`;
  return `${which}: ${{ working: "being worked on", done: "done", same: "nothing to change", failed: numbers.length === 1 ? "not done, its card says why" : "not done, their cards say why" }[what]}`;
}

function Said({ talk }: { talk: SetView["talk"] }) {
  const [all, setAll] = useState(false);
  if (!talk.length) return null;
  return (
    <div className={`stack-s set-said${all ? " is-all" : ""}`} role="log" aria-label="What you asked">
            {(all ? talk : talk.slice(-1)).map((t, n) => (
        <div key={n} className="small">
          <div className="set-you muted"><p title={all ? undefined : t.you}>You: {t.you}</p>
            {n === 0 && (talk.length > 1 || t.answer.length > 170) ? <button type="button" className="linklike" onClick={() => setAll(!all)}>{all ? "Less" : talk.length > 1 ? `All (${talk.length})` : "All of it"}</button> : null}</div>
          {t.state === "thinking" ? <p className="row-s"><span className="pulse pulse--live" aria-hidden="true" /><span>Reading it, up to a minute…</span></p>
            : t.state === "failed" ? <p className="field-error"><Icon name="alert" /><span>{t.answer}</span></p> : <p className="set-answer">{inline(t.answer || "Done.")}</p>}
          {t.taken_out?.length ? <p className="set-came"><span><Icon name="x" />Taken out: {t.taken_out.map((name, i) => <b key={i}>{i ? ", " : ""}{inline(name)}</b>)}</span></p> : null}
          {t.came?.length ? <p className="set-came">{t.came.map((c) => <span key={c.what} className={`set-came__${c.what}`}>
            {c.what === "working" ? <span className="pulse pulse--live" aria-hidden="true" /> : <Icon name={c.what === "failed" ? "alert" : "check"} />}{cameWords(c.what, c.numbers)}</span>)}</p> : null}
        </div>
      ))}
    </div>
  );
}

/* The one box: of the question they opened, or of all. */
function Box({ about, number, forget, any, sending, send }: {
  about?: SetQuestion; number: number; forget: () => void; any: boolean; sending: boolean; send: (words: string) => Promise<boolean>;
}) {
  const [words, setWords] = useState("");
  const box = useRef<HTMLTextAreaElement>(null);
  const go = () => { const said = words.trim(); if (said && !sending) void send(said).then((ok) => { if (ok) { setWords(""); box.current?.focus(); } }); };
  return (
    <form className="set-box" onSubmit={(e) => { e.preventDefault(); go(); }}>
      {about ? <span className="set-about small">Question {number}<IconButton icon="x" label="Say it of all the questions instead" onClick={forget} /></span> : any ? <span className="set-about set-about--all small">For all:</span> : null}
      <label className="sr-only" htmlFor="set-say">{about ? `What to change in question ${number}` : "What to change in the questions"}</label>
      <textarea id="set-say" ref={box} className="textarea" rows={1} value={words} onChange={(e) => setWords(e.target.value)}
        onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); go(); } }}
        placeholder={about ? "Change something in it, or ask: easier numbers, a hint, why is this wrong?" : any ? "Change something, or ask: all shorter, question 2 harder, two more on…" : "Which questions do you want?"} />
      <Button submit icon="send" loading={sending} loadingLabel="Sending…" disabled={!words.trim()}>{any ? "Send" : "Make them"}</Button>
    </form>
  );
}
