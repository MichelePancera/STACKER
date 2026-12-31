/*
 * Improve, on its page (/banks/<bank>/analysis/<run>, agents/improve.py): one road of four steps, always whole at the top,
 * and one filled button at each. 1 it looks for what could be better; 2 you leave ticked what you want; 3 the changes are
 * made; 4 you see what changed, before and after in the same preview, and add it to your bank.
 *
 * Michele, 2026-12-30: "not sure what to click when to click, what if I improve twice without saving, how can I really see
 * the differences in the preview". So: every improvement is saved on the question's draft by itself, and Look again starts
 * from that draft; the preview has a Before and an After, on the same variant, and says when the difference can't be seen
 * in it (it is in the marking). What was left out stays below, folded, and can still be asked for.
 */
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router";
import { analysisApi, api, ApiError, type AnalysisView, type Prepared, type WrittenLine } from "../api";
import { draftHref, editHref, questionHref } from "../bankData";
import { AtWork, Stages } from "../components/AtWork";
import { BackLink, Button, Icon } from "../components/ui";
import { StudentPreview } from "../preview/StudentPreview";
import { useImproveCost } from "../settings/models";
import { hrefFor } from "../shell/pages";
import { AddToBank } from "./AddToBank";
import { DiscardDraftDialog } from "./bankDialogs";
import { AllTried, isSettled, Now, OtherVariants, PART_WORDS, plural, Row, type Acts } from "./findings";
import { findDraft } from "./todo";
import { Different } from "./VersionChanges";
import { personName, useDrafts } from "./workData";

const STEPS = ["Look", "Choose", "Improve", "See and add"];
type Act = (what: string, go: () => Promise<AnalysisView>) => Promise<void>;

export function ImproveView({ view, busy, problem, act, aiReady }:
  { view: AnalysisView; busy: string; problem: string | null; act: Act; aiReady: boolean | null }) {
  const { bank, run } = view;
  const navigate = useNavigate();
  const drafts = useDrafts(bank);
  const [picked, setPicked] = useState("");
  const [discarding, setDiscarding] = useState(false);
  const [again, setAgain] = useState(false);
  const one = view.total === 1;
  const it = one ? "it" : "them";
  const cost = useImproveCost();
  const items = view.fixes.items;
  const done = items.filter((i) => i.state === "done");
  const failed = items.filter((i) => i.state === "failed");
  const making = view.fixes.running;
  const stopped = !view.running && view.parts.some((p) => p.state === "stopped" || p.state === "failed");
  const seeing = !making && done.length > 0;
  const at = making ? 2 : seeing ? 3 : view.running ? 0 : 1;

  const acts: Acts = { bank, run, busy, open: "", setOpen: () => undefined, improve: view.improve,
    choose: (finding, path, on, fine) => { void act(finding, () => analysisApi.choose(bank, run, finding, path, on, fine)); } };
  const fixNow = () => { void act("fixNow", () => analysisApi.fixNow(bank, run)); };

  // The question the preview shows: the one picked, else the first with something said of it, else the first.
  const itemOf = (path: string) => items.find((i) => i.path === path);
  const said = (path: string) => view.findings.flatMap((f) => f.questions.filter((q) => q.path === path && !isSettled(q)).map((q) => ({ f, q })));
  const planOf = (path: string) => view.improve?.plans.find((p) => p.path === path && p.state !== "done");
  const shown = picked || done[0]?.path || view.questions.find((q) => said(q.path).length)?.path || view.questions[0].path;
  const branch = done.find((i) => i.branch)?.branch || view.fixes.branch;
  const draft = seeing ? findDraft(drafts.data?.drafts ?? [], done[0].file, branch) : null;
  const readDrafts = drafts.reload;
  useEffect(() => { if (seeing) readDrafts(); }, [seeing, readDrafts]);
  const me = drafts.data?.me ?? "";

  const lookAgain = () => {
    setAgain(true);
    analysisApi.improve(bank, view.questions.map((q) => q.file)).then((v) => navigate(hrefFor("analysis", { bank, run: v.run })), () => setAgain(false));
  };
  const reasons = [...new Set(view.parts.map((p) => p.said).filter(Boolean))];
  const things = view.findings.flatMap((f) => f.questions.filter((q) => q.decision === "batch")).length;
  const open = view.findings.flatMap((f) => f.questions.filter((q) => !isSettled(q))).length;   // said of them, ticked or not
  const back = one ? <BackLink to={view.improve?.drafts.length || done.length ? draftHref(bank, view.questions[0].file) : questionHref(bank, view.questions[0].file)} label="Question" />
    : <BackLink to={hrefFor("questions", { bank })} label="Questions" />;

  return (
    <div className="page stack-l">
      {back}
      <div className="spread">
        <h1 className="t-h1">{one ? `Improve “${view.questions[0].name}”` : `Improve ${view.total} questions`}</h1>
        <Stages names={STEPS} at={at} label="Where this is" />
      </div>

      {making ? (
        <AtWork title={one || items.length === 1 ? "Improving it" : `Improving: ${done.length} of ${items.length} done`} since={view.fixes.started} cost={view.cost_usd}
          action={<Button kind="stop" size="sm" icon="stop" onClick={() => { void act("fixStop", () => analysisApi.fixStop(bank, run)); }}>Stop</Button>}>
          <ul className="an-now small">{items.filter((i) => i.state === "writing").map((i) => <li key={i.key}>{items.length > 1 ? <b>{i.title}: </b> : null}{i.said || "Reading the question"}…</li>)}</ul>
          <p className="small muted">Usually one to three minutes. You can leave this page: it goes on, and waits for you in a draft.</p>
        </AtWork>
      ) : view.running ? (
        <AtWork title={things ? `Looking: ${plural(things, "thing")} to improve so far` : `Looking for what could be better in ${it}`} since={view.started} cost={view.cost_usd}
          action={<Button kind="stop" size="sm" icon="stop" loading={view.stopping} loadingLabel="Stopping…" onClick={() => { void act("stop", () => analysisApi.stop(bank, run)); }}>Stop</Button>}>
          <Now view={view} />
          <p className="small muted">Nothing is changed yet: you choose first, and see about what the changes cost.</p>
        </AtWork>
      ) : (
        <section className={seeing ? "card card--pad imp-verdict is-done" : "card card--pad imp-verdict"} aria-label="How it stands">
          <div className="stack-s">
            <h2 className="t-h2">{seeing ? (one ? "Improved" : `${done.length} of ${items.length} improved`) : verdict(view, things, open)}</h2>
            <p className="small muted">{seeing ? `Saved on a draft. Students still get your bank's version, until you add ${it}.`
              : things || open || view.chosen ? "Take the tick away from what you don't want. Only what is ticked is changed, and STACK checks the result."
                : "Nothing was changed."}</p>
            {reasons.map((r) => <p className="small field-error" key={r}><Icon name="alert" /><span>{view.parts.filter((p) => p.said === r).map((p) => PART_WORDS[p.id]).join(", ")}: {r}</span></p>)}
          </div>
          {stopped ? <Button size="sm" loading={busy === "go"} onClick={() => { void act("go", () => analysisApi.go(bank, run)); }}>{view.parts.some((p) => p.state === "failed") ? "Try the rest again" : "Carry on"}</Button> : null}
        </section>
      )}

      {view.more && !view.running && !making && !seeing ? (
        <section className="card card--pad" aria-label="The other random variants">
          <OtherVariants more={view.more} busy={busy === "every"} go={() => { void act("every", () => analysisApi.go(bank, run, undefined, true)); }} />
        </section>
      ) : null}

      {view.all_tried && !making && !seeing ? <section className="card card--pad" aria-label="The other random variants"><AllTried done={view.all_tried} /></section> : null}

      <div className="imp">
        <div className="stack">
          {view.questions.map((q) => {
            const item = itemOf(q.path);
            const left = said(q.path);
            const plan = planOf(q.path);
            const settledIt = item?.state === "done";
            if (!item && !left.length && !plan && !one) return null;
            const list = <>{left.map((o) => <Row key={o.f.id} finding={o.f} q={o.q} acts={acts} />)}{plan ? <PlanTick path={q.path} on={plan.state === "write"} acts={acts} /> : null}</>;
            return (
              <section key={q.path} className={`card card--pad stack-s${!one && shown === q.path ? " is-shown" : ""}`} aria-label={q.name}>
                {one ? null : (
                  <div className="spread">
                    <h3 className="t-h3">{q.name}{q.where ? <span className="small muted"> · {q.where}</span> : null}</h3>
                    {shown === q.path ? <span className="small muted">Beside, as students see it</span>
                      : <Button kind="quiet" size="sm" icon="eye" onClick={() => setPicked(q.path)}>Look at it</Button>}
                  </div>
                )}
                {item && item.state !== "waiting" && item.state !== "writing" ? <Outcome item={item} /> : null}
                {item?.state === "waiting" ? <p className="small muted">Waiting its turn.</p> : null}
                {making && item?.state === "writing" ? <p className="small live-now"><span className="pulse pulse--live" aria-hidden="true" />{item.said || "Reading the question"}…</p> : null}
                {settledIt && (left.length || plan) ? (
                  <details className="an-folded"><summary>{`Not changed (${left.length + (plan ? 1 : 0)})`}</summary><div className="stack-s">
                    <p className="small muted">Tick one to have it done too.</p>{list}</div></details>
                ) : making ? null : left.length || plan ? list : !item ? <p className="muted small">{view.running ? "Nothing so far." : "Nothing to improve in it."}</p> : null}
              </section>
            );
          })}
        </div>
        <Compare key={shown} view={view} path={shown} after={itemOf(shown)?.state === "done" ? itemOf(shown)! : null} />
      </div>

      {problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
      {making ? null : seeing ? (
        <div className="an-bar card card--pad spread">
          <p className="small">{failed.length ? `${plural(failed.length, "question")} couldn't be improved: why is on ${failed.length === 1 ? "its" : "their"} card. ` : ""}
            <b>Look again</b> starts from this draft, so nothing done here is lost.</p>
          <div className="btn-group">
            {branch ? <Button kind="quiet" size="sm" icon="trash" onClick={() => setDiscarding(true)}>Discard</Button> : null}
            {one ? <Button size="sm" icon="edit" to={editHref(bank, view.questions[0].file)}>Edit</Button> : null}
            {view.chosen ? <Button size="sm" icon="bolt" loading={busy === "fixNow"} loadingLabel="Starting…" onClick={fixNow}>{`Do the ${view.chosen === 1 ? "one" : view.chosen} just ticked`}</Button>
              : <Button size="sm" icon="refresh" loading={again} loadingLabel="Starting…" onClick={lookAgain}>Look again</Button>}
            {branch ? <AddToBank target={{ kind: "draft", bank, branch }} titles={(draft?.questions ?? done.map((i) => i.file)).map((f) => draft?.titles[f] || done.find((i) => i.file === f)?.title || f)}
              label={(draft?.questions.length ?? done.length) > 1 ? `Add all ${draft?.questions.length ?? done.length} to bank` : undefined}
              share={{ bank, paths: draft?.questions ?? done.map((i) => i.file) }} reading={!drafts.data && !drafts.error}
              closes={draft?.requests.filter((r) => r.closes).map((r) => r.number) ?? []}
              others={(draft?.working ?? []).filter((login) => login && login !== me).map((login) => personName(login, me))}
              onDone={() => navigate(one ? questionHref(bank, view.questions[0].file) : hrefFor("questions", { bank }))} /> : null}
          </div>
        </div>
      ) : view.chosen ? (
        <div className="an-bar card card--pad spread">
          <p className="small">{view.cannot_fix_here || (view.running ? "Still looking: more may come. The button wakes up when it is done." : `${things ? plural(things, "thing") : "A plan"} ticked${things && view.improve?.plans.some((p) => p.state === "write") ? ", and a plan to write" : ""}. Your bank stays as it is.${cost(view.chosen)}`)}</p>
          <Button kind="primary" icon="bolt" disabled={!!view.cannot_fix_here || aiReady === false || view.running} reason={aiReady === false ? "It needs an AI key" : undefined}
            loading={busy === "fixNow"} loadingLabel="Starting…" onClick={fixNow}>{one ? "Improve it" : `Improve ${view.chosen === view.total ? "them all" : `these ${view.chosen}`}`}</Button>
        </div>
      ) : !view.running ? (
        <div className="btn-group"><Button kind="primary" to={one ? questionHref(bank, view.questions[0].file) : hrefFor("questions", { bank })}>{one ? "Back to the question" : "Back to your questions"}</Button></div>
      ) : null}
      {discarding ? <DiscardDraftDialog bank={bank} branch={branch} name={one ? view.questions[0].name : `${done.length} questions`} onClose={() => setDiscarding(false)}
        onStarted={() => navigate(one ? questionHref(bank, view.questions[0].file) : hrefFor("questions", { bank }))} /> : null}
    </div>
  );
}

function verdict(view: AnalysisView, things: number, open: number): string {
  const plans = view.improve?.plans.filter((p) => p.state === "write").length ?? 0;
  if (things) return `${plural(things, "thing")} to improve${plans ? `, and ${plans === 1 ? "a plan" : `${plans} plans`} to write` : ""}`;
  if (open) return `${plural(open, "suggestion")}, none ticked`;   // it said "nothing needs changing" once both ticks were taken away (T40, 2026-12-31)
  if (view.unchecked) return "STACK couldn't check all of it";
  if (view.parts.some((p) => p.state !== "done")) return "It stopped before it was done";
  const good = view.total === 1 ? "It works well: nothing needs changing" : "They work well: nothing needs changing";
  return plans ? `${good}. Only ${plans === 1 ? "its plan is" : "their plans are"} missing` : good;
}

/* What was done to one question, or why not. */
function Outcome({ item }: { item: WrittenLine }) {
  if (item.state === "failed") return <p className="small field-error"><Icon name="alert" /><span>Not improved. {item.said}</span></p>;
  return (
    <>
      {item.checked.length ? <ul className="imp-checked small">{item.checked.map((c) => <li key={c}><Icon name="check" />{c}</li>)}</ul> : null}
      {item.said ? <p className="small an-notyet"><Icon name="alert" /><span>{item.said}.</span></p> : null}
      {item.changes?.parts.length ? (
        // The lines above say it in words: the code is there for whoever wants it (T05 and T58, 2026-12-31).
        <details className="small an-changes" data-explain="What changed"><summary>{`What changed, line by line (${item.changes.parts.map((p) => p.name).join(", ")})`}</summary>
          <div className="stack-s"><Different parts={item.changes.parts} />
          <p className="small muted">{item.changes.others.length ? `Also different: ${item.changes.others.join(", ")}.` : "Nothing else is different."}</p></div></details>
      ) : null}
    </>
  );
}

function PlanTick({ path, on, acts }: { path: string; on: boolean; acts: Acts }) {
  return (
    <label className="an-row">
      <input type="checkbox" checked={on} disabled={acts.busy === "PLAN"} onChange={(e) => acts.choose("PLAN", path, e.target.checked)} />
      <span className="an-row__what"><b className="small">Write its plan</b>
        <span className="small muted">A page in plain words beside the question: what it practises, what changes, what counts as right. For you, your colleagues and the AI. Students never see it.</span></span>
    </label>
  );
}

/* The question as a student sees it, beside the list: before the changes and after them, on the same variant. */
function Compare({ view, path, after }: { view: AnalysisView; path: string; after: WrittenLine | null }) {
  const { bank, run } = view;
  const [side, setSide] = useState<"before" | "after">("after");
  const [got, setGot] = useState<Partial<Record<"before" | "after", Prepared>>>({});
  const [error, setError] = useState<ApiError | null>(null);
  const [round, setRound] = useState(0);
  const now = after ? side : "before";
  const has = !!got[now];
  useEffect(() => {
    if (has) return;
    let live = true;
    setError(null);
    analysisApi.question(bank, run, path, now === "after").then((r) => api.prepareXml(r.xml)).then(
      (p) => { if (live) setGot((g) => ({ ...g, [now]: p })); }, (e: ApiError) => { if (live) setError(e); });
    return () => { live = false; };
  }, [bank, run, path, now, has, round]);
  const again = () => { setGot({}); setRound((r) => r + 1); };
  const names = after?.changes?.parts.map((p) => p.name.toLowerCase()) ?? [];
  // A feedback or validation tag moves nothing the student sees: "the text changed" over two equal pages read as a preview gone stale (T58, 2026-12-31).
  const shows = (sign: string) => (after?.changes?.parts.find((p) => p.name.toLowerCase().includes("question text"))?.lines ?? [])
    .filter(([s]) => s === sign).map(([, line]) => line.replace(/\[\[(?:feedback|validation):\w+\]\]/g, "").replace(/\s+/g, " ").trim()).filter(Boolean).join(" ");
  const seen = shows("-") !== shows("+");
  const seed = view.findings.flatMap((f) => f.questions).find((q) => q.path === path)?.seed ?? null;
  const q = view.questions.find((one) => one.path === path)!;
  return (
    <aside className="imp__side stack-s" aria-label="As students see it">
      <div className="spread">
        <h2 className="t-h3">As students see it</h2>
        {after ? (
          <div className="seg" role="group" aria-label="Before or after the changes">
            <button type="button" aria-pressed={now === "before"} onClick={() => setSide("before")}>Before</button>
            <button type="button" aria-pressed={now === "after"} onClick={() => setSide("after")}>After</button>
          </div>
        ) : null}
      </div>
      {after && names.length ? <p className="small muted">{seen ? "The question's text changed: switch between the two to see it."
        : "The page looks the same before and after: what changed shows when you answer. Type the same answer in both."}</p> : null}
      <StudentPreview prepared={got[now] ?? null} error={error} onRetry={again} onExpired={again} versionKey={`${run}:${path}`} startSeed={seed} inPlace />
      <p className="small">{after ? null : <Link to={view.improve?.drafts.includes(path) ? draftHref(bank, q.file) : questionHref(bank, q.file)}>Open the question</Link>}</p>
    </aside>
  );
}
