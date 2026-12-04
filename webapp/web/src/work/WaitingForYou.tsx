/*
 * Waiting for you (docs/ui_restructure.md section 2.2): the box on top of a bank's Questions
 * page that says what waits for you, at most two lines, then a link to the rest in In progress.
 * Nothing shows when nothing waits. Several lines of one kind are one line ("3 batches are
 * paused", See them), so the box never repeats itself and the questions start near the top
 * (Michele, 2026-10-31: three "The batch for issue #… is paused" lines clogged the first page).
 * In progress still lists each one.
 *
 * The lines and their order are worked out in work/waiting.ts (useWaiting): a review ready,
 * a batch to look at, your drafts, an issue assigned to you, your quiz drafts. Lines from this
 * computer show at once; the draft and issue lines are GitHub reads and join when they return,
 * so the box never holds the list up (it is drawn beside it, not before it). Calling useWaiting
 * here is also what gives the top bar its In progress number: the bar makes no read of its own.
 *
 * `filled`: the first line's button is the page's one filled button. The page says no when
 * something else on it is (the ticked questions' bar, the empty bank's start card).
 */
import { Link } from "react-router";
import { nextState } from "../components/nextActions";
import { hrefFor, placeById } from "../shell/pages";
import { useWaiting, type WorkLine, type WorkLineKind } from "./waiting";
import { WorkCard } from "./WorkCard";

/* How many lines the box shows before "All in In progress". */
const MOST = 2;

/* What a kind's lines say together, n of them; batches by what they wait for when they all wait for the same. */
function together(kind: WorkLineKind, lines: WorkLine[]): string {
  const n = lines.length;
  if (kind === "batch") {
    const all = (end: string) => lines.every((l) => l.text.endsWith(end));
    return all("is paused") ? `${n} batches are paused` : all("is ready to start") ? `${n} batches are ready to start`
      : all("has plans to approve") ? `${n} batches have plans to approve`
        : all("has questions to review") ? `${n} batches have questions to review` : `${n} batches need a look`;
  }
  return {
    conversation: `${n} questions with the AI wait for you`,
    draft: `${n} of your drafts are waiting`,
    plan_draft: `${n} questions are planned, not written yet`,   // not "hold only a plan": a cold reviewer, 2026-10-31
    quiz_draft: `${n} of your quiz drafts are waiting`,
    issue: `${n} issues are assigned to you`,
  }[kind];
}

/* The lines with each kind's several lines made one, in the order their first one came. */
function grouped(bank: string, lines: WorkLine[]): WorkLine[] {
  const byKind = new Map<WorkLineKind, WorkLine[]>();
  for (const line of lines) byKind.set(line.kind, [...(byKind.get(line.kind) ?? []), line]);
  return [...byKind.entries()].map(([kind, some]) => some.length === 1 ? some[0] : {
    id: `several-${kind}`, kind, text: together(kind, some), verb: "see_them", local: some.every((l) => l.local),
    href: hrefFor(kind === "issue" ? "requests" : "drafts", { bank }),
  });
}

export function WaitingForYou({ bank, filled }: { bank: string; filled: boolean }) {
  const { lines, loading } = useWaiting(bank);
  const title = nextState("waiting", "some")?.say ?? "";
  const shown = grouped(bank, lines).slice(0, MOST);
  const inProgress = placeById("in_progress")?.label ?? "";
  return (
    <>
      {/* For screen readers: the GitHub reads are still out (the box may grow when they return). */}
      <p className="sr-only" role="status" aria-busy={loading || undefined}>{loading ? "Checking what waits for you…" : ""}</p>
      {shown.length ? (
        <section className="waiting" aria-label={title}>
          <h2 className="waiting__title">{title}</h2>
          <div className="waiting__lines">
            {shown.map((line, i) => <WorkCard key={line.id} line={line} bank={bank} filled={filled && i === 0} />)}
          </div>
          {lines.length > shown.length ? (
            <Link className="waiting__more small" to={hrefFor("drafts", { bank })}>See all {lines.length} in {inProgress} →</Link>
          ) : null}
        </section>
      ) : null}
    </>
  );
}
