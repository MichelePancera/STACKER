/*
 * What an analysis and an Improve both show of a question: what was found, to tick or not, and the steps of the look
 * (pages/AnalysisPage.tsx, work/ImproveView.tsx).
 */
import type { ReactNode } from "react";
import type { AnalysisFinding, AnalysisPart, AnalysisQuestion, AnalysisTried, AnalysisView } from "../api";
import { inline } from "../chat/ChatPanel";
import { Button, Icon } from "../components/ui";

export const plural = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;
export const PART_WORDS: Record<AnalysisPart["id"], string> = {
  check: "Checked on STACK", variants: "Every random variant tried", groups: "Sorted by topic", reading: "Tried by the AI", group_review: "Each topic reviewed", missing: "What is missing", teaching: "Studied as teaching",
};
/* The parts in the order they tend to end, for the eye; making the groups and reviewing them is one step to the person. */
const STEPS: AnalysisPart["id"][] = ["check", "groups", "group_review", "missing", "reading", "teaching", "variants"];
/* What a question's row can do, shared by the two ways of listing. */
export interface Acts {
  bank: string; run: string; busy: string; open: string; setOpen: (path: string) => void;
  choose: (finding: string, path: string, on: boolean, fine?: boolean) => void;
  improve: AnalysisView["improve"];
}

/* Settled: put right in the draft, or fine as the person says. */
export const isSettled = (q: AnalysisQuestion) => q.decision === "fixed" || q.decision === "skipped";
export const isOpen = (f: AnalysisFinding) => f.questions.some((q) => !isSettled(q));

export function stepsOf(view: AnalysisView): AnalysisPart[] {
  const byId = new Map(view.parts.map((p) => [p.id, p]));
  const review = byId.get("group_review");
  if (byId.get("groups")?.state === "done" && review) byId.delete("groups"); else if (review) byId.delete("group_review");
  return STEPS.map((id) => byId.get(id)).filter((p): p is AnalysisPart => !!p);
}

export function Part({ part, view }: { part: AnalysisPart; view: AnalysisView }) {
  const count = view.total === 1 ? "" : part.id === "check" ? ` ${view.checked} of ${view.total}` : part.id === "variants" && part.state !== "waiting" ? ` ${view.many_variants - view.variants_left} of ${view.many_variants}`
    : part.id === "reading" && view.read ? ` ${view.read} of ${view.total}` : "";
  return (
    <li className={`an-part an-part--${part.state}`}>
      {part.state === "running" ? <span className="pulse pulse--live" aria-hidden="true" /> : part.state === "done" ? <Icon name="check" /> : part.state === "failed" ? <Icon name="alert" /> : <span className="an-dot" aria-hidden="true" />}
      <span>{PART_WORDS[part.id]}{count}<span className="sr-only"> ({part.state})</span>{part.state === "stopped" ? " (stopped)" : ""}</span>
    </li>
  );
}

/* How much of the whole analysis is done, 0 to 1: the variants take most of the time, so they weigh most. The page looked
   finished with 24 questions of 28 still to go through (Michele, 2026-12-31). */
export function shareDone(view: AnalysisView): number {
  const of = (part: AnalysisPart) => (["done", "failed", "stopped"].includes(part.state) ? 1
    : part.id === "check" ? view.checked / Math.max(1, view.total) : part.id === "reading" ? view.read / Math.max(1, view.total)
    : part.id === "variants" && part.state === "running" ? (view.many_variants - view.variants_left + view.now.reduce((sum, q) => sum + q.share, 0)) / Math.max(1, view.many_variants) : 0);
  const weight = (part: AnalysisPart) => (part.id === "variants" ? 5 : 1);
  return view.parts.reduce((sum, p) => sum + weight(p) * of(p), 0) / Math.max(1, view.parts.reduce((sum, p) => sum + weight(p), 0));
}
/* What is going on at this moment, a line for each part at work: a page that only says "running" reads as stuck. */
export function Now({ view }: { view: AnalysisView }) {
  const at = (id: AnalysisPart["id"]) => view.parts.find((p) => p.id === id)?.state === "running";
  const names = view.now.slice(0, 3).map((q) => q.name).join(", ") + (view.now.length > 3 ? ` and ${view.now.length - 3} more` : "");
  const lines = [
    at("check") && (names ? `STACK is typing the model answers and the usual slips into ${names}.` : "STACK is starting on the questions."),
    at("variants") && view.now.length > 0 && `Now on ${view.now.slice(0, 3).map((q) => `${q.name} (${Math.round(q.share * 100)}%)`).join(", ")}${view.now.length > 3 ? ` and ${view.now.length - 3} more` : ""}.`,
    at("variants") && `${view.minutes_left ? `About ${plural(view.minutes_left, "minute")} left. ` : ""}STACK is trying the other random variants, in case one behaves differently. It is free, and anything new is added to the report.`,
    at("groups") && "The AI is sorting the questions into groups by topic.",
    at("reading") && "The AI is typing answers a student might give, right and wrong. STACK marks them, and a second reader looks at every mark that seems unfair.",
    at("group_review") && "The AI is reading each group as a set: the order, the repeats.",
    at("missing") && "The AI is looking for what these questions don't cover yet.",
    at("teaching") && "The AI is studying the whole set as teaching: what a student learns from it, and what is never asked.",
  ].filter((l): l is string => !!l);
  return <ul className="an-now small muted">{lines.map((l) => <li key={l}>{l}</li>)}</ul>;
}

/* Said once the rest is done: how many variants were tried, what that can miss, and the way to try them all (Michele, 2026-12-31). */
export function OtherVariants({ more, busy, go }: { more: NonNullable<AnalysisView["more"]>; busy: boolean; go: () => void }) {
  const many = more.questions > 1;
  return (
    <div className="spread">
      <div className="stack-s">
        <p className="small"><b>{many ? `${more.questions} questions have more random variants` : "It has more random variants"}.</b> {`Only ${more.tried} of ${many ? "each" : "them"} were tried.`}</p>
        <p className="small muted">{`What this can miss: a question that goes wrong only with certain numbers, such as a division by zero, two options that come out the same, or a right answer marked wrong. The students who get those numbers would meet it. Trying them all is free, takes ${more.minutes < 1 ? "less than a minute" : `about ${plural(more.minutes, "minute")}`}, and you can stop at any time.`}</p>
      </div>
      <Button size="sm" loading={busy} onClick={go}>Try every variant</Button>
    </div>
  );
}

/* Trying them all has ended: what came of it, where the offer was. */
export function AllTried({ done }: { done: NonNullable<AnalysisView["all_tried"]> }) {
  return (
    <p className="small"><Icon name={done.wrong ? "alert" : "check"} />{" "}<b>{`Every random variant was tried: ${done.variants}${done.questions > 1 ? ` in ${done.questions} questions` : ""}.`}</b>{" "}
      {done.wrong ? `${done.questions > 1 ? `In ${plural(done.wrong, "question")} ` : ""}STACK found something to put right: it is in the list.` : "All of them work in STACK."}</p>
  );
}

/* One question under one finding: tick it, look at it, or say it is fine. */
export function Row({ finding, q, acts, name, look }: { finding: AnalysisFinding; q: AnalysisQuestion; acts: Acts; name?: boolean; look?: ReactNode }) {
  const opened = name && acts.open === `${finding.id} ${q.path}`;
  const chosen = q.decision === "batch";
  const tick = <input type="checkbox" aria-label={`Put right: ${q.name}, ${finding.title.toLowerCase()}`} checked={chosen} disabled={acts.busy === finding.id}
    onChange={(e) => acts.choose(finding.id, q.path, e.target.checked)} />;
  return (
    <div className="stack-s">
      <div className="an-row">
        {acts.improve ? tick : null}
        <div className="an-row__what">
          {name ? <span><b>{q.name}</b>{q.where ? <span className="small muted"> · {q.where}</span> : null}</span> : <b className="small">{finding.title}</b>}
          {q.tried.length ? q.tried.map((t, i) => <Tried key={i} t={t} />) : <span className="small muted">{inline(q.detail)}</span>}
          {acts.improve && finding.of_question ? <span className="small muted">This changes the question itself: tick it if you want that.</span> : null}
        </div>
        <div className="btn-group">
          {/* A bare tick on the left didn't say that something was to be done (Michele, 2026-12-31): the tick is in a button that names it. */}
          {acts.improve ? null : <label className={chosen ? "btn btn--sm an-pick is-on" : "btn btn--sm an-pick"}>{tick}<span>{chosen ? "To be fixed" : "Fix it"}</span></label>}
          {name ? <Button kind="quiet" size="sm" expanded={opened} onClick={() => acts.setOpen(`${finding.id} ${q.path}`)}>{opened ? "Close" : "Look at it"}</Button> : null}
          {/* In an Improve everything comes ticked: taking the tick away says it, and two ways to say one thing were read as two things. */}
          {acts.improve ? null : <Button kind="quiet" size="sm" disabled={acts.busy === finding.id} onClick={() => acts.choose(finding.id, q.path, true, true)}>It's fine</Button>}
        </div>
      </div>
      {opened ? look : null}
    </div>
  );
}

/* An answer the AI typed, what STACK gave it, and what the AI thinks of that. */
function Tried({ t }: { t: AnalysisTried }) {
  if (t.coincides) {
    return (
      <span className="small"><code className="an-typed">{t.typed}</code> is taken as right on {t.full} of {t.variants} variants, probably because the mistake gives the right value there.
        The marking is fine, but there the question can't tell who made it. <span className="muted">{t.why ? <>The mistake: {inline(t.why.replace(/[.\s]+$/, ""))}.</> : null}</span></span>
    );
  }
  const got = t.invalid ? "is refused by the box" : t.full === t.variants ? "gets full marks" : t.full === 0 ? "loses marks"
    : `gets full marks on ${t.full} of ${t.variants} variants`;
  return (
    <span className="small"><code className="an-typed">{t.typed}</code> {got}. <span className="muted">The AI says it is {t.said}{t.why ? <>: {inline(t.why.replace(/[.\s]+$/, ""))}</> : null}.</span></span>
  );
}

