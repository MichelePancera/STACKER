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
 * IMPROVE (work/Improve.tsx) is an analysis of one question or a few, and has this address too: work/ImproveView.tsx draws it.
 *
 * What STACK found, and what an AI only thinks, are never mixed: "To fix" is STACK's own checks; in "For you to judge"
 * the marking is certain and who is right isn't; the rest is suggestions, folded.
 */
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import {
  analysisApi, api, ApiError, type AnalysisFinding, type AnalysisQuestion, type AnalysisTeaching, type AnalysisView, type Prepared,
} from "../api";
import { editHref, justAddedTo, shortDate } from "../bankData";
import { useAiReady } from "../chat/aiParts";
import { useScreen } from "../chat/useChat";
import { inline } from "../chat/ChatPanel";
import { BackLink, Button, ErrorCard, Icon, useToast } from "../components/ui";
import { WrittenList } from "../components/WrittenList";
import { AtWork } from "../components/AtWork";
import { inCents, useImproveCost } from "../settings/models";
import { chosenWords } from "../work/Analyze";
import { StudentPreview } from "../preview/StudentPreview";
import { APP_NAME } from "../shell/appName";
import { forgetBankWork } from "../work/workData";
import { AllTried, isOpen, isSettled, Now, OtherVariants, Part, PART_WORDS, plural, Row, shareDone, stepsOf, type Acts } from "../work/findings";
import { ImproveView } from "../work/ImproveView";
import { hrefFor, nameThisAddress } from "../shell/pages";

type Level = AnalysisFinding["level"];
const LEVELS: { id: Level; title: string; says: string }[] = [
  { id: "fix", title: "To fix", says: "STACK's own checks fail on these, so students would meet the problem. Fix them with the AI, or by hand." },
  { id: "doubt", title: "For you to judge", says: "The AI typed these answers and STACK marked them. The marks are certain; whether they are fair is yours to say." },
  { id: "better", title: "Could be better", says: "They work. These are suggestions: press Fix it on the ones you agree with." },
];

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
  const atWork = running || !!view?.fixes.running;
  useEffect(() => {
    if (!atWork) return;
    const timer = window.setInterval(() => { void load(); }, 2000);
    return () => window.clearInterval(timer);
  }, [atWork, load]);

  // Improve is this page too: from a draft, "Back to Analysis" named something nobody had asked for (T29, 2026-12-30).
  const { pathname } = useLocation();
  useEffect(() => { nameThisAddress(pathname, improving); }, [improving, pathname]);

  // Each question put right is on a draft: In progress reads its drafts again (it stayed empty, T05, 2026-12-29).
  const putRight = view?.fixes.items.filter((i) => i.state === "done").length ?? 0;
  useEffect(() => { if (putRight) forgetBankWork(bank); }, [putRight, bank]);

  const fixCost = useImproveCost();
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

  if (view.improve) return <ImproveView view={view} busy={busy} problem={problem} act={act} aiReady={aiReady} />;

  const acts: Acts = { bank, run, busy, open, setOpen: (path) => setOpen(path === open ? "" : path),
    improve: view.improve,
    choose: (finding, path, on, fine) => { void act(finding, () => analysisApi.choose(bank, run, finding, path, on, fine)); } };
  // What STACK itself refuses is to be fixed: with nothing chosen yet, the bar at the foot offers all of it in one press.
  const mustFix = view.findings.filter((f) => f.level === "fix" && isOpen(f));
  const questionsToFix = new Set(mustFix.flatMap((f) => f.questions.filter((q) => !isSettled(q)).map((q) => q.path))).size;
  const cost = fixCost(view.chosen || questionsToFix);
  // "I don't know what happens if I press it before the end" (Michele, 2026-12-31).
  const meanwhile = running && !view?.cannot_fix_here ? " No need to wait for the analysis: it goes on beside this, and what it finds later you can fix afterwards." : "";
  const fixAll = () => act("fixNow", async () => {
    for (const f of mustFix) {
      const left = f.questions.filter((q) => !isSettled(q));
      if (left.length === f.questions.length) await analysisApi.choose(bank, run, f.id, "*", true, false);
      else for (const q of left) await analysisApi.choose(bank, run, f.id, q.path, true, false);
    }
    return analysisApi.fixNow(bank, run);
  });
  const stopped = !running && view.parts.some((p) => p.state === "stopped" || p.state === "failed");
  const shown = view.findings.filter((f) => !only || f.level === only);
  const saidFine = view.findings.flatMap((f) => f.questions.filter((q) => q.decision === "skipped").map((q) => ({ f, q })));

  return (
    <div className="page page--narrow stack-l">
      <BackLink to={hrefFor("overview", { bank })} label="Overview" />
      <div className="spread">
        <div>
          <h1 className="t-h1">{`Analysis of ${bank}`}</h1>
          <p className="muted small">{view.only.length && view.only.length < 3 ? `${chosenWords(view.only)} · ` : ""}{`${plural(view.total, "question")} · `}{shortDate(view.created)}
            {view.ai && !running ? <> · <b>{`the AI cost ${inCents(view.cost_usd)}`}</b></> : null}</p>
        </div>
        <div className="btn-group">
          {/* Come here from a file just brought in: the questions are what one wants next, and the check goes on (T30, 2026-12-29). */}
          {justAddedTo(bank).size ? <Link className="btn btn--sm" to={hrefFor("questions", { bank })}>See the questions</Link> : null}
          {stopped ? <Button size="sm" loading={busy === "go"} onClick={() => act("go", () => analysisApi.go(bank, run))}>{view.parts.some((p) => p.state === "failed") ? "Try the rest again" : "Carry on"}</Button> : null}
          {view.conclusion && !running ? <Button size="sm" icon="copy" onClick={() => { navigator.clipboard?.writeText(view.conclusion).then(() => toast("Copied: how they stand, in one paragraph for an email.", true), () => undefined); }}>Copy the conclusion</Button> : null}
          {view.checked ? <a className="btn btn--sm" href={analysisApi.reportHref(bank, run)} onClick={() => toast("The report is on its way to your downloads.", true)}><Icon name="download" /><span>Save the report</span></a> : null}
        </div>
      </div>

      {running ? (
        <AtWork title={view.step} share={shareDone(view)} since={view.started} cost={view.ai ? view.cost_usd : undefined}
          action={<Button kind="stop" size="sm" icon="stop" loading={view.stopping} loadingLabel="Stopping…" onClick={() => act("stop", () => analysisApi.stop(bank, run))}>Stop</Button>}>
          <Now view={view} />
          <p className="small muted">You can read the report, start fixing or leave this page: it goes on. If you stop it, nothing is lost: Carry on starts again from there.</p>
        </AtWork>
      ) : null}

      <section className="card card--pad stack" aria-label="How they stand">
        {view.checked ? <h2 className="t-h2">{verdict(view)}</h2> : null}
        <ul className="an-parts">{stepsOf(view).map((p) => <Part key={p.id} part={p} view={view} />)}</ul>
        {[...new Set(view.parts.map((p) => p.said).filter(Boolean))].map((said) => (
          // One cause, such as a key that ran out, stops several parts: said once, with the parts it stopped.
          <p className="small field-error" key={said}><Icon name="alert" /><span>{view.parts.filter((p) => p.said === said).map((p) => PART_WORDS[p.id]).join(", ")}: {said}</span></p>
        ))}
        <Standing view={view} only={only} setOnly={setOnly} />
        {view.total > 1 ? <Mosaic view={view} /> : null}
        {view.unchecked ? <p className="small muted">{plural(view.unchecked, "question")} couldn't be checked: STACK didn't answer.</p> : null}
        {!view.ai ? (
          <div className="spread">
            <p className="small muted">Checked on STACK only, which is free. The AI can also type answers into each question, right and wrong, and say what is missing.</p>
            <Button size="sm" disabled={aiReady === false} reason={aiReady === false ? "It needs an AI key" : undefined} loading={busy === "ai"}
              onClick={() => act("ai", () => analysisApi.go(bank, run, true))}>Have the AI try them</Button>
          </div>
        ) : null}
        {view.more && !running ? <OtherVariants more={view.more} busy={busy === "every"} go={() => { void act("every", () => analysisApi.go(bank, run, undefined, true)); }} /> : null}
        {view.all_tried ? <AllTried done={view.all_tried} /> : null}
      </section>

      {view.fixes.items.length ? (
        <WrittenList label="What is being put right" bank={bank} made={view.fixes} stop={() => { void act("fixStop", () => analysisApi.fixStop(bank, run)); }}
          title={(done, of) => (view.fixes.running ? `Putting right: ${done} of ${of} done` : `${done} of ${of} put right`)} />
      ) : null}

      {shown.some(isOpen) ? (
        <div className="modes__row" role="group" aria-label="How to list them">
          <button type="button" className="mode" aria-pressed={!byQuestion} onClick={() => setByQuestion(false)}>By problem</button>
          <button type="button" className="mode" aria-pressed={byQuestion} onClick={() => setByQuestion(true)}>By question</button>
        </div>
      ) : null}
      {byQuestion ? <ByQuestion findings={shown} acts={acts} /> : LEVELS.map((level) => {
        const found = shown.filter((f) => f.level === level.id && isOpen(f));
        if (!found.length) return null;
        const list = found.map((f) => <Finding key={f.id} finding={f} acts={acts} />);
        return level.id === "better" && !only
          ? <Folded key={level.id} title={`${level.title} (${plural(found.length, "remark")} on ${plural(new Set(found.flatMap((f) => f.questions.map((q) => q.path))).size, "question")})`} says={level.says}>{list}</Folded>
          : <section key={level.id} className="stack" aria-label={level.title}><div><h2 className="t-h2">{level.title}</h2><p className="small muted">{level.says}</p></div>{list}</section>;
      })}
      {!running && view.checked && !view.findings.some(isOpen) ? <p className="muted">Nothing is left to settle in these questions.</p> : null}

      {running && view.ai && !only ? <Forming view={view} /> : null}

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
          <p className="small">{view.cannot_fix_here || "The AI changes only what was found and STACK checks each one. They come in one draft: your bank stays as it is until you add them."}{cost}{meanwhile}</p>
          <div className="btn-group">
            <Button kind="quiet" size="sm" disabled={!!view.cannot_fix_here} loading={busy === "batch"} loadingLabel="Making the list…" onClick={() => { void asBatch(); }}
              title="A batch: you agree a plan with the AI for each question, practice students try it, and you review it. Slower. It makes an issue in your bank.">Go through them one by one</Button>
            <Button kind="primary" icon="bolt" disabled={!!view.cannot_fix_here || aiReady === false} reason={aiReady === false ? "It needs an AI key" : undefined}
              loading={busy === "fixNow"} loadingLabel="Starting…" onClick={() => act("fixNow", () => analysisApi.fixNow(bank, run))}>
              {view.chosen === 1 ? "Put it right with the AI" : `Put the ${view.chosen} you chose right with the AI`}</Button>
          </div>
        </div>
      ) : questionsToFix && !view.fixes.running ? (
        <div className="an-bar card card--pad spread">
          <div>
            <p><b>{questionsToFix === 1 ? "1 question needs fixing" : `${questionsToFix} questions need fixing`}</b></p>
            <p className="small">{view.cannot_fix_here || "The AI changes only what was found, STACK checks it, and it comes as a draft: your bank stays as it is until you add it."}{cost}{meanwhile}</p>
          </div>
          <Button kind="primary" icon="bolt" disabled={!!view.cannot_fix_here || aiReady === false} reason={aiReady === false ? "It needs an AI key" : undefined}
            loading={busy === "fixNow"} loadingLabel="Starting…" onClick={() => { void fixAll(); }}>{questionsToFix === 1 ? "Fix it with the AI" : `Fix the ${questionsToFix} with the AI`}</Button>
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
  if (view.running) return better ? `Still looking: so far nothing is wrong, and ${better} could be better.` : "Still looking: nothing to fix so far.";
  const nothing = fixed ? `${fixed} put right in your draft, nothing else to fix` : "Nothing to fix";
  // "Nothing to fix." over a suggestion, or over an AI that had stopped, read as a contradiction (blind tester, 2026-12-29).
  const halfDone = view.ai && !view.running && view.parts.some((p) => p.state !== "done");
  // Whose word it is: a plot that misses a zero was among the AI's remarks, under "Nothing to fix" (T32, 2026-12-30).
  if (better && !fixed) return `Nothing is broken: STACK accepts them, and the AI suggests a change to ${better}.${halfDone ? " One of its steps didn't finish." : ""}`;
  return `${nothing}${better ? `, ${better} could be better` : ""}.${halfDone ? " One of the AI's steps didn't finish." : ""}`;
}

/* The set in one bar: how many of each, and pressing one shows only those. */
function Standing({ view, only, setOnly }: { view: AnalysisView; only: Level | null; setOnly: (l: Level | null) => void }) {
  const c = view.counts;
  // "Nothing to say" only once the AI has looked: until then a question has only passed STACK's checks.
  const looked = view.ai && view.parts.find((p) => p.id === "reading")?.state === "done";
  const waiting = view.total - c.fix - c.doubt - c.better - c.fixed - c.fine;
  const putRight = new Set(view.fixes.items.filter((i) => i.state === "done").map((i) => i.path));
  const good = view.questions.filter((q) => q.checked && !view.level_of[q.path] && !putRight.has(q.path));
  const kinds: { id: string; n: number; says: string; level?: Level }[] = [
    { id: "fix", n: c.fix, says: "to fix", level: "fix" }, { id: "doubt", n: c.doubt, says: "for you to judge", level: "doubt" },
    { id: "better", n: c.better, says: "could be better", level: "better" }, { id: "fixed", n: c.fixed, says: "put right in your draft" },
    { id: "fine", n: c.fine, says: looked ? "good as they are" : "pass STACK's checks" }, { id: "waiting", n: waiting, says: view.running ? "still to check" : "not checked" },
  ];
  return (
    <div className="stack-s" role="group" aria-label={view.headline}>
      {/* Full from the first minute, it read as "finished" (Michele, 2026-12-31): drawn once it is. */}
      {view.running ? null : <div className="an-standing" aria-hidden="true">
        {kinds.filter((k) => k.n > 0).map((k) => <span key={k.id} className={`an-standing__part is-${k.id}`} style={{ flexGrow: k.n }} />)}
      </div>}
      <div className="an-legend">
        {kinds.filter((k) => k.n > 0).map((k) => {
          const inner = <><span className={`an-swatch is-${k.id}`} aria-hidden="true" /><b>{k.n}</b><span>{k.says}</span></>;
          return k.level
            ? <button type="button" key={k.id} className="an-count" aria-pressed={only === k.level} title={only === k.level ? "Show everything again" : "Show only these"}
              onClick={() => setOnly(only === k.level ? null : k.level!)}>{inner}</button>
            : <span key={k.id} className="an-count is-plain">{inner}</span>;
        })}
      </div>
      {/* By name: "1 nothing to say" over a list with an idea on every question, and which one it was nobody could tell (T32, 2026-12-31). */}
      {looked && good.length && good.length <= 12
        ? <p className="small muted">Good as {good.length === 1 ? "it is" : "they are"}: {good.map((q) => q.name).join(", ")}. An idea the AI had on {good.length === 1 ? "it" : "them"} is listed below, but not counted.</p> : null}
    </div>
  );
}

/* Every question as a small square that takes its colour as it is looked at: one sees the set being gone through. */
function Mosaic({ view }: { view: AnalysisView }) {
  const now = new Set(view.now.map((q) => q.name));
  const colour = (q: AnalysisView["questions"][number]) => (now.has(q.name) ? "is-looking" : !q.checked ? "is-waiting" : `is-${view.level_of[q.path] ?? "fine"}`);
  if (view.total > 600) return null;
  return <div className="an-mosaic" aria-hidden="true">{view.questions.map((q) => <span key={q.path} className={colour(q)} title={q.name} />)}</div>;
}

/* The parts of the report still to come, in their places: what will be there, before it is. */
function Forming({ view }: { view: AnalysisView }) {
  const coming = (id: string) => ["running", "waiting"].includes(view.parts.find((p) => p.id === id)?.state ?? "");
  const parts = [
    coming("teaching") && !view.teaching && ["As teaching", "What a student learns from the set, what is never asked, which usual mistakes get an answer."],
    coming("missing") && !view.missing.length && ["What is missing", "Questions that would make the set more complete, ready to be written."],
    coming("group_review") && ["Group by group", "How the questions go together: the order, the jumps, the repeats."],
  ].filter((p): p is string[] => !!p);
  if (!parts.length) return null;
  return (
    <section className="an-forming" aria-label="Still to come in the report">
      {parts.map(([title, says]) => (
        <div className="card card--pad stack-s" key={title}><h2 className="t-h3">{title}</h2><p className="small muted">{says}</p>
          <span className="skel" aria-hidden="true" /><span className="skel" aria-hidden="true" /></div>
      ))}
    </section>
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
        }}>{ticked < left.length ? "Fix all of these" : "Take them all off"}</Button> : null}
      </div>
      {left.slice(0, all ? left.length : SHOWN).map((q) => <Row key={q.path} finding={finding} q={q} acts={acts} name look={<Look q={q} acts={acts} />} />)}
      {left.length > SHOWN ? <Button kind="quiet" size="sm" onClick={() => setAll(!all)}>{all ? "Show fewer" : `Show all ${left.length}`}</Button> : null}
    </div>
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
      <p className="row-s small"><Link to={hrefFor("question", { bank, path: q.file })}>Open it in your bank</Link><Link to={editHref(bank, q.file)}>Edit it yourself</Link></p>
    </div>
  );
}

/* The same findings, a card for each question: everything said of it in one place. */
function ByQuestion({ findings, acts }: { findings: AnalysisFinding[]; acts: Acts }) {
  const [all, setAll] = useState(false);
  const cards = useMemo(() => {
    const found = new Map<string, { q: AnalysisQuestion; said: { f: AnalysisFinding; q: AnalysisQuestion }[] }>();
    // The findings come the worst first, so the questions do too.
    for (const f of findings) for (const q of f.questions) {
      if (isSettled(q)) continue;
      if (!found.has(q.path)) found.set(q.path, { q, said: [] });
      found.get(q.path)!.said.push({ f, q });
    }
    return [...found.values()];
  }, [findings]);
  const some = 20;
  return (
    <div className="stack">
      {cards.slice(0, all ? cards.length : some).map(({ q, said }) => {
        const opened = acts.open === q.path;
        return (
          <div className="card card--pad stack-s" key={q.path}>
            <div className="spread">
              <h3 className="t-h3">{q.name}{q.where ? <span className="small muted"> · {q.where}</span> : null}</h3>
              <Button kind="quiet" size="sm" expanded={opened} label={`${opened ? "Close" : "Look at"} ${q.name}`} onClick={() => acts.setOpen(q.path)}>{opened ? "Close" : "Look at it"}</Button>
            </div>
            {opened ? <Look q={q} acts={acts} /> : null}
            {said.map(({ f, q: one }) => <Row key={f.id} finding={f} q={one} acts={acts} />)}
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
            <input type="checkbox" data-explain="Have it written" checked={m.decision === "batch"} disabled={acts.busy === m.id} onChange={(e) => acts.choose(m.id, "", e.target.checked)} />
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
