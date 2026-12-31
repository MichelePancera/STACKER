/*
 * What STACK made of each question, in the bank's list (agents/checked_marks.py; Michele, 2026-12-31: "a green tick that
 * little by little covers the whole bank").
 *
 *   a hollow green tick   checked on some of its variants
 *   a full green tick     checked on all of them, the usual answers tried
 *   "Look at this"        STACK found something: a press shows what, in an analysis of this question alone (free)
 *   nothing               not checked as it stands now
 *
 * It says the question works in STACK, not that somebody approved it: that is ReviewBadge's.
 */
import { useEffect, useState } from "react";
import { useNavigate } from "react-router";
import { analysisApi, api, ApiError, type CheckedMark, type QuestionItem } from "../api";
import { plural, shortDate } from "../bankData";
import { Icon, useToast } from "../components/ui";
import { hrefFor } from "../shell/pages";

const AGAIN_MS = 15_000;
export type Checked = Record<string, CheckedMark>;

/* The bank's marks, asked again while the page is looked at: they come as the checks go. */
export function useChecked(bank: string): Checked {
  const [found, setFound] = useState<{ bank: string; checked: Checked }>({ bank, checked: {} });
  useEffect(() => {
    let live = true;
    const read = () => { if (!document.hidden) api.checkedMarks(bank).then((r) => { if (live) setFound({ bank, checked: r.checked }); }, () => {}); };
    read();
    const timer = window.setInterval(read, AGAIN_MS);
    return () => { live = false; window.clearInterval(timer); };
  }, [bank]);
  return found.bank === bank ? found.checked : {};
}

const whenOf = (mark: CheckedMark) => shortDate(new Date(mark.at * 1000).toISOString());

export function CheckedTick({ bank, path, mark }: { bank: string; path: string; mark?: CheckedMark }) {
  const navigate = useNavigate();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  if (!mark) return null;
  if (mark.state === "found") {
    const look = () => {
      setBusy(true);
      analysisApi.begin(bank, [path], false, "").then(({ run }) => navigate(hrefFor("analysis", { bank, run })),
        (e) => { setBusy(false); toast(e instanceof ApiError ? e.detail : String(e), false); });
    };
    return (
      <button type="button" className="badge badge--warning tick-found" disabled={busy} onClick={look}
        title={`STACK found something wrong in it (${whenOf(mark)}). Press to see what, and put it right.`}>
        {busy ? "Opening…" : "Look at this"}</button>
    );
  }
  const on = mark.variants === 1 ? "" : mark.tried === mark.variants ? ` on all its ${mark.variants} variants` : ` on ${mark.tried} of its ${mark.variants} variants`;
  // Hollow with every variant tried: only the question's own tests were run, not the usual answers (agents/checked_marks.py's `deep`).
  const words = `Checked with STACK${on}, ${whenOf(mark)}: ${mark.state === "some" && mark.tried === mark.variants ? "it works, and passes any test of its own" : "it works, and the usual answers are marked right"}.`;
  return <span className={mark.state === "all" ? "tick tick--all" : "tick"} title={words} role="img" aria-label={words}><Icon name="check" /></span>;
}

/* "12 of 30 checked": of a category, or of the whole bank (`bar`). Nothing until something was checked. */
export function CheckedCount({ questions, checked, bar }: { questions: QuestionItem[]; checked: Checked; bar?: boolean }) {
  const marks = questions.map((q) => checked[q.path]).filter(Boolean);
  if (!marks.length) return null;
  const found = marks.filter((m) => m.state === "found").length;
  const said = `${marks.length === questions.length ? "All" : `${marks.length} of ${questions.length}`} checked with STACK`;
  if (!bar) return <span className="small muted">· {marks.length === questions.length && !found ? <span className="ok">all checked</span> : `${marks.length} checked`}{found ? `, ${found} to look at` : ""}</span>;
  return (
    <p className="checked-bar small" title="The ticks beside the questions: STACK tried each with its usual answers. A question that changes loses its tick.">
      <span className="checked-bar__track" aria-hidden="true"><span style={{ width: `${(marks.length / questions.length) * 100}%` }} /></span>
      <span>{said}{found ? `, ${plural(found, "question")} to look at` : ""}</span>
    </p>
  );
}
