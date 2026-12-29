/*
 * One analysis of a bank's questions (/banks/<bank>/analysis/<run>): what Analyze opens
 * (components/Modes.tsx; Michele, 2026-12-29). It runs on the server (agents/analysis_run.py) and this page fills in as
 * it goes: leaving the page stops nothing.
 *
 * From the top: how far it is, with Stop or Carry on; how the set stands, one bar whose parts are also its filters; then
 * what to do about it, by problem or by question. A question opens in place, to try as a student, beside what was
 * found: nobody can say whether `(x+2)^2` deserves the mark without seeing what was asked. The person says "It's fine",
 * or ticks it; what is ticked is put right together, at once and in one draft (agents/analysis_fix.py), or, for a
 * longer road, planned as a batch.
 *
 * IMPROVE (work/Improve.tsx) opens this same page on one question or a few: what is found comes ticked, with the plan of
 * a question that has none, and one button makes the changes. No groups, no batch: it is about these questions, not a set.
 *
 * What STACK found, and what an AI only thinks, are never mixed: "To fix" is STACK's own checks; in "For you to judge"
 * the marking is certain and who is right isn't; the rest is suggestions, folded.
 */
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router";
import {
  analysisApi, api, ApiError, type AnalysisFinding, type AnalysisPart, type AnalysisQuestion, type AnalysisTeaching, type AnalysisTried, type AnalysisView, type Prepared,
} from "../api";
import { draftHref, editHref, justAddedTo, questionHref, shortDate } from "../bankData";
import { useAiReady } from "../chat/aiParts";
import { useScreen } from "../chat/useChat";
import { inline } from "../chat/ChatPanel";
import { BackLink, Button, ErrorCard, Icon, useToast } from "../components/ui";
import { WrittenList } from "../components/WrittenList";
import { chosenWords } from "../components/AskBox";
import { StudentPreview } from "../preview/StudentPreview";
import { APP_NAME } from "../shell/appName";
import { forgetBankWork } from "../work/workData";
import { hrefFor } from "../shell/pages";

const PART_WORDS: Record<AnalysisPart["id"], string> = {
  check: "Checked on STACK", variants: "Every random variant tried", groups: "Sorted by topic", reading: "Tried by the AI", group_review: "Groups reviewed", missing: "What is missing", teaching: "Studied as teaching",
};
/* The parts in the order they tend to end, for the eye; making the groups and reviewing them is one step to the person. */
const STEPS: AnalysisPart["id"][] = ["check", "groups", "group_review", "missing", "reading", "teaching", "variants"];
type Level = AnalysisFinding["level"];
const LEVELS: { id: Level; title: string; says: string }[] = [
  { id: "fix", title: "To fix", says: "STACK's own checks fail on these." },
  { id: "doubt", title: "For you to judge", says: "The AI typed these answers and STACK marked them. The marks are certain; whether they are fair is yours to say." },
  { id: "better", title: "Could be better", says: "They work. These are suggestions." },
];
const plural = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;

/* What a question's row can do, shared by the two ways of listing. */
interface Acts {
  bank: string; run: string; busy: string; open: string; setOpen: (path: string) => void;
  choose: (finding: string, path: string, on: boolean, fine?: boolean) => void;
  improve: AnalysisView["improve"];
}

export function AnalysisPage() {
  const { bank = "", run = "" } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const [view, setView] = useState<AnalysisView | null>(null);
  const [failure, setFailure] = useState<ApiError | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState("");
  const [only, setOnly] = useState<Level | null>(null);
  const [byQuestion, setByQuestion] = useState(false);
  const [open, setOpen] = useState("");
  const aiReady = useAiReady();
  useScreen({ page: "analysis", bank_name: bank });
  const improving = view?.improve ? (view.total === 1 ? `Improve “${view.questions[0].name}”` : `Improve ${view.total} questions`) : "";
  useEffect(() => { document.title = `${improving || `Analysis of ${bank}`} · ${APP_NAME}`; }, [bank, improving]);

  const load = useCallback(() => analysisApi.view(bank, run).then((v) => { setView(v); setFailure(null); }, (e: ApiError) => setFailure(e)), [bank, run]);
  useEffect(() => { setView(null); void load(); }, [load]);
  const running = !!view?.running;
  // One question alone: it stands open beside what is said of it, there is nothing to pick.
  const alone = view?.improve && view.total === 1 ? view.questions[0].path : "";
  useEffect(() => { if (alone) setOpen(alone); }, [alone]);
  const atWork = running || !!view?.fixes.running;
  useEffect(() => {
    if (!atWork) return;
    const timer = window.setInterval(() => { void load(); }, 2000);
    return () => window.clearInterval(timer);
  }, [atWork, load]);

  // Each question put right is on a draft: In progress reads its drafts again (it stayed empty, T05, 2026-12-29).
  const putRight = view?.fixes.items.filter((i) => i.state === "done").length ?? 0;
  useEffect(() => { if (putRight) forgetBankWork(bank); }, [putRight, bank]);

  const act = async (what: string, go: () => Promise<AnalysisView>) => {
    setBusy(what);
    setProblem(null);
    try { setView(await go()); } catch (e) { setProblem(e instanceof ApiError ? e.detail : String(e)); }
    setBusy("");
  };
  const asBatch = async () => {
    setBusy("batch");
    setProblem(null);
    try {
      const { number } = await analysisApi.fix(bank, run);
      navigate(hrefFor("batch", { bank, number }));
    } catch (e) { setProblem(e instanceof ApiError ? e.detail : String(e)); setBusy(""); }
  };

  if (failure && !view) {
    return (
      <div className="page page--narrow stack-l">
        <BackLink to={hrefFor("overview", { bank })} label="Overview" />
        <ErrorCard title="We couldn't open this analysis." safe={failure.detail} actions={<Button onClick={() => { void load(); }}>Try again</Button>} />
      </div>
    );
  }
  if (!view) return <div className="page page--narrow"><p className="muted" role="status">Opening the analysis…</p></div>;

  const acts: Acts = { bank, run, busy, open, setOpen: (path) => setOpen(path === open ? "" : path),
    improve: view.improve,
    choose: (finding, path, on, fine) => { void act(finding, () => analysisApi.choose(bank, run, finding, path, on, fine)); } };
  const stopped = !running && view.parts.some((p) => p.state === "stopped" || p.state === "failed");
  const shown = view.findings.filter((f) => !only || f.level === only);
  const saidFine = view.findings.flatMap((f) => f.questions.filter((q) => q.decision === "skipped").map((q) => ({ f, q })));

  return (
    <div className="page page--narrow stack-l">
      {!view.improve ? <BackLink to={hrefFor("overview", { bank })} label="Overview" />
        : view.total === 1 ? <BackLink to={view.improve.drafts.length ? draftHref(bank, view.questions[0].file) : questionHref(bank, view.questions[0].file)} label="Question" />
        : <BackLink to={hrefFor("questions", { bank })} label="Questions" />}
      <div className="spread">
        <div>
          <h1 className="t-h1">{improving || `Analysis of ${bank}`}</h1>
          <p className="muted small">{view.only.length && view.only.length < 3 ? `${chosenWords(view.only)} · ` : ""}{view.improve ? "" : `${plural(view.total, "question")} · `}{shortDate(view.created)}
            {view.cost_usd >= 0.005 ? ` · AI cost so far $${view.cost_usd.toFixed(2)}` : ""}</p>
        </div>
        <div className="btn-group">
          {/* Come here from a file just brought in: the questions are what one wants next, and the check goes on (T30, 2026-12-29). */}
          {!view.improve && justAddedTo(bank).size ? <Link className="btn btn--sm" to={hrefFor("questions", { bank })}>See the questions</Link> : null}
          {running ? <Button kind="stop" size="sm" icon="stop" loading={view.stopping} loadingLabel="Stopping…" onClick={() => act("stop", () => analysisApi.stop(bank, run))}>Stop</Button>
            : stopped ? <Button size="sm" loading={busy === "go"} onClick={() => act("go", () => analysisApi.go(bank, run))}>{view.parts.some((p) => p.state === "failed") ? "Try the rest again" : "Carry on"}</Button> : null}
          {view.conclusion && !running && !view.improve ? <Button size="sm" icon="copy" onClick={() => { navigator.clipboard?.writeText(view.conclusion).then(() => toast("Copied: how they stand, in one paragraph for an email.", true), () => undefined); }}>Copy the conclusion</Button> : null}
          {view.checked && !view.improve ? <a className="btn btn--sm" href={analysisApi.reportHref(bank, run)} onClick={() => toast("The report is on its way to your downloads.", true)}><Icon name="download" /><span>Save the report</span></a> : null}
        </div>
      </div>

      <section className="card card--pad stack" aria-label="How they stand">
        {view.checked ? <h2 className="t-h2">{view.improve ? improveVerdict(view) : verdict(view)}</h2> : null}
        <ul className="an-parts">{stepsOf(view).map((p) => <Part key={p.id} part={p} view={view} />)}</ul>
        {[...new Set(view.parts.map((p) => p.said).filter(Boolean))].map((said) => (
          // One cause, such as a key that ran out, stops several parts: said once, with the parts it stopped.
          <p className="small field-error" key={said}><Icon name="alert" /><span>{view.parts.filter((p) => p.said === said).map((p) => PART_WORDS[p.id]).join(", ")}: {said}</span></p>
        ))}
        {!view.improve ? <Standing view={view} only={only} setOnly={setOnly} /> : null}
        {running ? <Now view={view} /> : null}
        {view.unchecked ? <p className="small muted">{plural(view.unchecked, "question")} couldn't be checked: STACK didn't answer.</p> : null}
        {!view.ai ? (
          <div className="spread">
            <p className="small muted">Checked on STACK only, which is free. The AI can also type answers into each question, right and wrong, and say what is missing.</p>
            <Button size="sm" disabled={aiReady === false} reason={aiReady === false ? "It needs an AI key" : undefined} loading={busy === "ai"}
              onClick={() => act("ai", () => analysisApi.go(bank, run, true))}>Have the AI try them</Button>
          </div>
        ) : null}
      </section>

      {view.fixes.items.length ? (
        <WrittenList label="What is being put right" bank={bank} made={view.fixes} stop={() => { void act("fixStop", () => analysisApi.fixStop(bank, run)); }}
          title={(done, of) => view.improve ? (view.fixes.running ? of === 1 ? "Improving it" : `Improving: ${done} of ${of} done` : of === 1 && done ? "Improved" : `${done} of ${of} improved`) : (view.fixes.running ? `Putting right: ${done} of ${of} done` : `${done} of ${of} put right`)} />
      ) : null}

      {shown.some(isOpen) && !view.improve ? (
        <div className="modes__row" role="group" aria-label="How to list them">
          <button type="button" className="mode" aria-pressed={!byQuestion} onClick={() => setByQuestion(false)}>By problem</button>
          <button type="button" className="mode" aria-pressed={byQuestion} onClick={() => setByQuestion(true)}>By question</button>
        </div>
      ) : null}
      {byQuestion || view.improve ? <ByQuestion findings={shown} acts={acts} plans={only ? [] : view.improve?.plans} questions={view.questions} /> : LEVELS.map((level) => {
        const found = shown.filter((f) => f.level === level.id && isOpen(f));
        if (!found.length) return null;
        const list = found.map((f) => <Finding key={f.id} finding={f} acts={acts} />);
        return level.id === "better" && !only
          ? <Folded key={level.id} title={`${level.title} (${found.length})`} says={level.says}>{list}</Folded>
          : <section key={level.id} className="stack" aria-label={level.title}><div><h2 className="t-h2">{level.title}</h2><p className="small muted">{level.says}</p></div>{list}</section>;
      })}
      {!running && view.checked && !view.improve && !view.findings.some(isOpen) ? <p className="muted">Nothing is left to settle in these questions.</p> : null}

      {!only && view.teaching ? <Teaching study={view.teaching} acts={acts} /> : null}

      {!only && view.missing.length ? <Missing view={view} acts={acts} /> : null}

      {!only && view.groups.length ? (
        <Folded title={`Group by group (${view.groups.length})`} says="How the questions go together, and what a reviewer says of each group.">
          {view.groups.map((g) => (
            <div className="card card--pad stack-s" key={g.id}>
              <h3 className="t-h3">{g.title}</h3>
              <p className="small muted">{g.goal} {plural(g.questions.length, "question")}{g.kind === "sequence" ? ", in order" : ""}.</p>
              {view.teaching?.learns[g.id] ? <p className="small">A student who does it can: {inline(view.teaching.learns[g.id].can)} <span className="muted">It doesn't show: {inline(view.teaching.learns[g.id].unseen)}</span></p> : null}
              {g.works ? <p className="small">{inline(g.works)}</p> : null}
              {g.issues.length ? <ul className="small">{g.issues.map((i, n) => <li key={n}>{inline(i.what)} <span className="muted">{inline(i.change)}</span></li>)}</ul> : null}
            </div>
          ))}
        </Folded>
      ) : null}

      {saidFine.length ? (
        <Folded title={`You said these are fine (${saidFine.length})`} says="They are no longer counted.">
          <ul className="small">{saidFine.map(({ f, q }) => (
            <li key={f.id + q.path}>{q.name}: {f.title.toLowerCase()}{" "}
              <Button kind="quiet" size="sm" onClick={() => acts.choose(f.id, q.path, false, true)}>Put it back</Button></li>
          ))}</ul>
        </Folded>
      ) : null}

      {problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
      {view.chosen && !view.fixes.running ? (
        <div className="an-bar card card--pad spread">
          <p className="small">{view.cannot_fix_here || (view.improve && view.total === 1 ? "The AI changes only what is ticked, and STACK checks it. It comes as a draft: your bank stays as it is until you add it." : "The AI changes only what was found and STACK checks each one. They come in one draft: your bank stays as it is until you add them.")}{view.improve && running ? " It is still looking: more may come." : ""}</p>
          <div className="btn-group">
            {view.improve ? null : <Button kind="quiet" size="sm" disabled={!!view.cannot_fix_here} loading={busy === "batch"} loadingLabel="Making the list…" onClick={() => { void asBatch(); }}
              title="A batch: you agree a plan with the AI for each question, practice students try it, and you review it. Slower. It makes an issue in your bank.">Go through them one by one</Button>}
            <Button kind="primary" icon="bolt" disabled={!!view.cannot_fix_here || aiReady === false || (!!view.improve && running)} reason={aiReady === false ? "It needs an AI key" : undefined}
              loading={busy === "fixNow"} loadingLabel="Starting…" onClick={() => act("fixNow", () => analysisApi.fixNow(bank, run))}>
              {view.improve ? (view.total === 1 ? "Improve it" : `Improve ${view.chosen === view.total ? "them all" : `these ${view.chosen}`}`) : view.chosen === 1 ? "Put it right with the AI" : `Put the ${view.chosen} right with the AI`}</Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}

/* The answer to "are they all right?", before the bar: only what must be fixed and what only the person can judge. */
function verdict(view: AnalysisView): string {
  const { fix, doubt, better, fixed } = view.counts;
  const of = view.checked < view.total ? `the ${view.checked} checked so far` : view.total === 1 ? "one question" : `${view.total}`;
  const said = [fix ? `${fix} of ${of} ${fix === 1 ? "needs" : "need"} fixing` : "", doubt ? `${doubt}${fix ? "" : ` of ${of}`} for you to judge` : ""].filter(Boolean);
  // While the AI still tries answers, what is said can change: a head of department nearly passed on "Nothing to fix" (T05, 2026-12-29).
  if (said.length) return `${said.join(", ")}${view.running ? " so far" : ""}.`;
  // Never "nothing to fix" over questions STACK did not answer for.
  if (view.unchecked) return view.unchecked >= view.checked ? "STACK couldn't check these questions." : "Nothing to fix in those STACK could check.";
  // While it runs, that it runs comes first: "Nothing to fix so far" was read as the answer (T05, twice).
  if (view.running) return `Still looking: nothing to fix so far${better ? `, ${better} could be better` : ""}.`;
  const nothing = fixed ? "Nothing is left to fix" : "Nothing to fix";
  // "Nothing to fix." over a suggestion, or over an AI that had stopped, read as a contradiction (blind tester, 2026-12-29).
  const halfDone = view.ai && !view.running && view.parts.some((p) => p.state !== "done");
  return `${nothing}${better ? `, ${better} could be better` : ""}${halfDone ? " \u00b7 the AI's part isn't done" : ""}.`;
}

/* What an Improve answers first: whether there is anything to improve at all. */
function improveVerdict(view: AnalysisView): string {
  const things = view.findings.flatMap((f) => f.questions.filter((q) => q.decision === "batch")).length;
  const plans = view.improve?.plans.filter((p) => p.state === "write").length ?? 0;
  const done = view.fixes.items.some((i) => i.state === "done");
  if (things) return `${plural(things, "thing")} to improve${plans && !view.running ? `, and ${plans === 1 ? "a plan" : `${plans} plans`} to write` : ""}${view.running ? " so far" : ""}.`;
  if (view.running) return "Looking for what could be better.";
  if (view.unchecked) return "STACK couldn't check all of it.";
  if (view.parts.some((p) => p.state !== "done")) return "It stopped before it was done.";
  const good = done ? "The changes are made" : view.total === 1 ? "It works well: nothing needs changing" : "They work well: nothing needs changing";
  return plans && !done ? `${good}. Only ${plans === 1 ? "its plan is" : "their plans are"} missing.` : `${good}.`;
}

/* Settled: put right in the draft, or fine as the person says. */
const isSettled = (q: AnalysisQuestion) => q.decision === "fixed" || q.decision === "skipped";
const isOpen = (f: AnalysisFinding) => f.questions.some((q) => !isSettled(q));

function stepsOf(view: AnalysisView): AnalysisPart[] {
  const byId = new Map(view.parts.map((p) => [p.id, p]));
  const review = byId.get("group_review");
  if (byId.get("groups")?.state === "done" && review) byId.delete("groups"); else if (review) byId.delete("group_review");
  return STEPS.map((id) => byId.get(id)).filter((p): p is AnalysisPart => !!p);
}

function Part({ part, view }: { part: AnalysisPart; view: AnalysisView }) {
  const count = view.total === 1 ? "" : part.id === "check" ? ` ${view.checked} of ${view.total}` : part.id === "variants" && part.state !== "waiting" ? ` ${view.many_variants - view.variants_left} of ${view.many_variants}`
    : part.id === "reading" && view.read ? ` ${view.read} of ${view.total}` : "";
  return (
    <li className={`an-part an-part--${part.state}`}>
      {part.state === "running" ? <span className="pulse pulse--live" aria-hidden="true" /> : part.state === "done" ? <Icon name="check" /> : part.state === "failed" ? <Icon name="alert" /> : <span className="an-dot" aria-hidden="true" />}
      <span>{PART_WORDS[part.id]}{count}<span className="sr-only"> ({part.state})</span>{part.state === "stopped" ? " (stopped)" : ""}</span>
    </li>
  );
}

/* What is going on at this moment, a line for each part at work: a page that only says "running" reads as stuck. */
function Now({ view }: { view: AnalysisView }) {
  const at = (id: AnalysisPart["id"]) => view.parts.find((p) => p.id === id)?.state === "running";
  const names = view.now.slice(0, 3).join(", ") + (view.now.length > 3 ? ` and ${view.now.length - 3} more` : "");
  const lines = [
    at("check") && (names ? `STACK is typing the model answers and the usual slips into ${names}.` : "STACK is starting on the questions."),
    at("variants") && `STACK is going through every random variant${names ? ` of ${names}` : ""}. What you see above holds for the first few.`,
    at("groups") && "The AI is sorting the questions into groups by topic.",
    at("reading") && "The AI is typing answers a student might give, right and wrong. STACK marks them, and a second reader looks at every mark that seems unfair.",
    at("group_review") && "The AI is reading each group as a set: the order, the repeats.",
    at("missing") && "The AI is looking for what these questions don't cover yet.",
    at("teaching") && "The AI is studying the whole set as teaching: what a student learns from it, and what is never asked.",
  ].filter((l): l is string => !!l);
  return <ul className="an-now small muted" aria-live="off">{lines.map((l) => <li key={l}>{l}</li>)}</ul>;
}

/* The set in one bar: how many of each, and pressing one shows only those. */
function Standing({ view, only, setOnly }: { view: AnalysisView; only: Level | null; setOnly: (l: Level | null) => void }) {
  const c = view.counts;
  // "Nothing to say" only once the AI has looked: until then a question has only passed STACK's checks.
  const looked = view.ai && view.parts.find((p) => p.id === "reading")?.state === "done";
  const waiting = view.total - c.fix - c.doubt - c.better - c.fixed - c.fine;
  const kinds: { id: string; n: number; says: string; level?: Level }[] = [
    { id: "fix", n: c.fix, says: "to fix", level: "fix" }, { id: "doubt", n: c.doubt, says: "for you to judge", level: "doubt" },
    { id: "better", n: c.better, says: "could be better", level: "better" }, { id: "fixed", n: c.fixed, says: "put right in your draft" },
    { id: "fine", n: c.fine, says: looked ? "nothing to say" : "pass STACK's checks" }, { id: "waiting", n: waiting, says: view.running ? "still to check" : "not checked" },
  ];
  return (
    <div className="stack-s" role="group" aria-label={view.headline}>
      <div className="an-standing" aria-hidden="true">
        {kinds.filter((k) => k.n > 0).map((k) => <span key={k.id} className={`an-standing__part is-${k.id}`} style={{ flexGrow: k.n }} />)}
      </div>
      <div className="an-legend">
        {kinds.filter((k) => k.n > 0).map((k) => {
          const inner = <><span className={`an-swatch is-${k.id}`} aria-hidden="true" /><b>{k.n}</b><span>{k.says}</span></>;
          return k.level
            ? <button type="button" key={k.id} className="an-count" aria-pressed={only === k.level} title={only === k.level ? "Show everything again" : "Show only these"}
              onClick={() => setOnly(only === k.level ? null : k.level!)}>{inner}</button>
            : <span key={k.id} className="an-count is-plain">{inner}</span>;
        })}
      </div>
    </div>
  );
}

const SHOWN = 4;

function Finding({ finding, acts }: { finding: AnalysisFinding; acts: Acts }) {
  const [all, setAll] = useState(false);
  const left = finding.questions.filter((q) => !isSettled(q));
  const ticked = left.filter((q) => q.decision === "batch").length;
  return (
    <div className="card card--pad stack-s">
      <div className="spread">
        <h3 className="t-h3">{finding.title}{left.length > 1 ? <span className="muted"> · {plural(left.length, "question")}</span> : null}</h3>
        {left.length > 1 ? <Button kind="quiet" size="sm" disabled={acts.busy === finding.id} onClick={() => {
          // One at a time would be a request each: "*" is all of them, but never the ones already settled.
          if (left.length === finding.questions.length) acts.choose(finding.id, "*", ticked < left.length);
          else left.filter((q) => (q.decision === "batch") !== (ticked < left.length)).forEach((q) => acts.choose(finding.id, q.path, ticked < left.length));
        }}>{ticked < left.length ? "Tick all" : "Untick all"}</Button> : null}
      </div>
      {left.slice(0, all ? left.length : SHOWN).map((q) => <Row key={q.path} finding={finding} q={q} acts={acts} name />)}
      {left.length > SHOWN ? <Button kind="quiet" size="sm" onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${left.length}`}</Button> : null}
    </div>
  );
}

/* One question under one finding: tick it, look at it, or say it is fine. */
function Row({ finding, q, acts, name }: { finding: AnalysisFinding; q: AnalysisQuestion; acts: Acts; name?: boolean }) {
  const opened = name && acts.open === `${finding.id} ${q.path}`;
  return (
    <div className="stack-s">
      <div className="an-row">
        <input type="checkbox" aria-label={`Put right: ${q.name}, ${finding.title.toLowerCase()}`} checked={q.decision === "batch"} disabled={acts.busy === finding.id}
          onChange={(e) => acts.choose(finding.id, q.path, e.target.checked)} />
        <div className="an-row__what">
          {name ? <span><b>{q.name}</b>{q.where ? <span className="small muted"> · {q.where}</span> : null}</span> : <b className="small">{finding.title}</b>}
          {q.tried.length ? q.tried.map((t, i) => <Tried key={i} t={t} />) : <span className="small muted">{inline(q.detail)}</span>}
          {acts.improve && finding.of_question ? <span className="small muted">This changes the question itself: tick it if you want that.</span> : null}
        </div>
        <div className="btn-group">
          {name ? <Button kind="quiet" size="sm" expanded={opened} onClick={() => acts.setOpen(`${finding.id} ${q.path}`)}>{opened ? "Close" : "Look at it"}</Button> : null}
          {/* In an Improve everything comes ticked: taking the tick away says it, and two ways to say one thing were read as two things. */}
          {acts.improve ? null : <Button kind="quiet" size="sm" disabled={acts.busy === finding.id} onClick={() => acts.choose(finding.id, q.path, true, true)}>It's fine</Button>}
        </div>
      </div>
      {opened ? <Look q={q} acts={acts} /> : null}
    </div>
  );
}

/* An answer the AI typed, what STACK gave it, and what the AI thinks of that. */
function Tried({ t }: { t: AnalysisTried }) {
  const got = t.invalid ? "is refused by the box" : t.full === t.variants ? "gets full marks" : t.full === 0 ? "loses marks"
    : `gets full marks on ${t.full} of ${t.variants} variants`;
  return (
    <span className="small"><code className="an-typed">{t.typed}</code> {got}. <span className="muted">The AI says it is {t.said}{t.why ? <>: {inline(t.why.replace(/[.\s]+$/, ""))}</> : null}.</span></span>
  );
}

/* The question itself, in place: to try as a student. */
function Look({ q, acts }: { q: AnalysisQuestion; acts: Acts }) {
  const [prepared, setPrepared] = useState<Prepared | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [round, setRound] = useState(0);
  const { bank, run } = acts;
  useEffect(() => {
    let live = true;
    setError(null);
    analysisApi.question(bank, run, q.path).then((r) => api.prepareXml(r.xml)).then(
      (p) => { if (live) setPrepared(p); }, (e: ApiError) => { if (live) setError(e); });
    return () => { live = false; };
  }, [bank, run, q.path, round]);
  const again = () => setRound((r) => r + 1);
  return (
    <div className="an-look stack-s">
      <StudentPreview prepared={prepared} error={error} onRetry={again} onExpired={again} versionKey={`${run}:${q.path}`} startSeed={q.seed} inPlace />
      {acts.improve?.drafts.includes(q.path) ? <Link className="small" to={draftHref(bank, q.file)}>Open its draft</Link> : <Link className="small" to={hrefFor("question", { bank, path: q.file })}>Open it in your bank</Link>}{" · "}
      <Link className="small" to={editHref(bank, q.file)}>Edit it yourself</Link>
    </div>
  );
}

/* The same findings, a card for each question: everything said of it in one place. */
function ByQuestion({ findings, acts, plans = [], questions }: { findings: AnalysisFinding[]; acts: Acts;
  plans?: { path: string; state: string }[]; questions: AnalysisView["questions"] }) {
  const [all, setAll] = useState(false);
  const cards = useMemo(() => {
    const found = new Map<string, { q: AnalysisQuestion; said: { f: AnalysisFinding; q: AnalysisQuestion }[] }>();
    // The findings come the worst first, so the questions do too.
    for (const f of findings) for (const q of f.questions) {
      if (isSettled(q)) continue;
      if (!found.has(q.path)) found.set(q.path, { q, said: [] });
      found.get(q.path)!.said.push({ f, q });
    }
    // A question with nothing to say of it but no plan (Improve): a card with that alone.
    for (const p of plans) {
      const q = questions.find((one) => one.path === p.path);
      if (q && p.state !== "done" && !found.has(p.path)) found.set(p.path, { q: { path: q.path, file: q.file, name: q.name, where: q.where, tried: [], detail: "", seed: null, decision: "" }, said: [] });
    }
    return [...found.values()];
  }, [findings, plans, questions]);
  const some = 20;
  return (
    <div className="stack">
      {cards.slice(0, all ? cards.length : some).map(({ q, said }) => {
        const opened = acts.open === q.path;
        return (
          <div className="card card--pad stack-s" key={q.path}>
            <div className="spread">
              <h3 className="t-h3">{q.name}{q.where ? <span className="small muted"> · {q.where}</span> : null}</h3>
              <Button kind="quiet" size="sm" expanded={opened} onClick={() => acts.setOpen(q.path)}>{opened ? "Close" : "Look at it"}</Button>
            </div>
            {opened && !acts.improve ? <Look q={q} acts={acts} /> : null}
            {said.map(({ f, q: one }) => <Row key={f.id} finding={f} q={one} acts={acts} />)}
            {plans.filter((p) => p.path === q.path && p.state !== "done").map((p) => (
              <label className="an-row" key="plan">
                <input type="checkbox" checked={p.state === "write"} disabled={acts.busy === "PLAN"} onChange={(e) => acts.choose("PLAN", p.path, e.target.checked)} />
                <span className="an-row__what"><b className="small">Write its plan</b>
                  <span className="small muted">A page in plain words beside the question: what it practises, what changes, what counts as right. For you and your colleagues, and for the AI the next time it changes it. Students never see it.</span></span>
              </label>
            ))}
            {/* An Improve is read for what it would change: the question to try stands under that. */}
            {opened && acts.improve ? <Look q={q} acts={acts} /> : null}
          </div>
        );
      })}
      {cards.length > some && !all ? <Button onClick={() => setAll(true)}>{`Show all ${cards.length}`}</Button> : null}
    </div>
  );
}

/* The set as a course: what it asks of a student, what would improve it most, which usual mistakes get an answer. */
function Teaching({ study, acts }: { study: AnalysisTeaching; acts: Acts }) {
  return (
    <section className="stack" aria-label="As teaching">
      <div><h2 className="t-h2">As teaching</h2><p className="small muted">The AI's reading of the whole set, for you to weigh. It counts as no fault.</p></div>
      <div className="card card--pad stack-s">
        <p>{inline(study.picture)}</p>
        <h3 className="t-h3">What the questions ask of a student</h3>
        <ul className="an-asks small">{study.asks.map((a) => (
          <li key={a.says} className={a.n ? "" : "muted"}><span>{a.says[0].toUpperCase() + a.says.slice(1)}</span>
            <span className="an-asks__bar" aria-hidden="true"><i style={{ width: `${(100 * a.n) / Math.max(1, study.total)}%` }} /></span><b>{a.n}</b></li>
        ))}</ul>
      </div>
      {study.advice.length ? (
        <div className="card card--pad stack-s">
          <h3 className="t-h3">What would improve it most</h3>
          {study.advice.map((a) => (
            <div className="an-row" key={a.change}>
              {a.id && a.decision !== "fixed" ? <input type="checkbox" aria-label={`Have the AI do it: ${a.change}`} checked={a.decision === "batch"} disabled={acts.busy === a.id}
                onChange={(e) => acts.choose(a.id, "*", e.target.checked)} /> : <Icon name={a.decision === "fixed" ? "check" : "info"} />}
              <div className="an-row__what">
                <span>{inline(a.what)}</span>
                <span className="small"><b>To do:</b> {inline(a.change)}</span>
                {a.where.length ? <span className="small muted">{a.where.slice(0, 4).join(", ")}{a.where.length > 4 ? ` and ${a.where.length - 4} more` : ""}</span> : null}
              </div>
            </div>
          ))}
        </div>
      ) : null}
      {study.mistakes.length ? (
        <Folded title={`Usual mistakes, and what the student is told (${study.mistakes.length})`} says={`${study.mistakes.filter((m) => m.answered).length} of ${study.mistakes.length} get an answer that speaks to them.`}>
          <ul className="small">{study.mistakes.map((m) => <li key={m.what}>{inline(m.what)}: <b>{m.answered ? "answered" : "not answered"}</b>. <span className="muted">{inline(m.told)}</span></li>)}</ul>
        </Folded>
      ) : null}
      {study.strong.length ? <Folded title={`What it does well (${study.strong.length})`} says=""><ul className="small">{study.strong.map((s) => <li key={s}>{inline(s)}</li>)}</ul></Folded> : null}
    </section>
  );
}

const SUGGESTED = 5;

function Missing({ view, acts }: { view: AnalysisView; acts: Acts }) {
  const [all, setAll] = useState(false);
  const left = view.missing.filter((m) => m.decision !== "fixed" && m.decision !== "skipped");
  if (!left.length) return null;
  return (
    <section className="stack" aria-label="What is missing">
      <div><h2 className="t-h2">What is missing</h2><p className="small muted">Questions that would make the set more complete. Tick one to have it written.</p></div>
      <div className="card card--pad stack-s">
        {left.slice(0, all ? left.length : SUGGESTED).map((m) => (
          <label className="an-row" key={m.id}>
            <input type="checkbox" checked={m.decision === "batch"} disabled={acts.busy === m.id} onChange={(e) => acts.choose(m.id, "", e.target.checked)} />
            <span className="an-row__what"><b>{inline(m.what)}</b><span className="small muted">{inline(m.why)}{m.similar.length ? ` · Like: ${m.similar.slice(0, 2).join("; ")}` : ""}</span></span>
          </label>
        ))}
        {left.length > SUGGESTED ? <Button kind="quiet" size="sm" onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${left.length}`}</Button> : null}
      </div>
    </section>
  );
}

function Folded({ title, says, children }: { title: string; says: string; children: ReactNode }) {
  return <details className="an-folded"><summary><span className="t-h2">{title}</span></summary><div className="stack"><p className="small muted">{says}</p>{children}</div></details>;
}
