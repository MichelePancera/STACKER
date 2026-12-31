/*
 * How far a question being written is: a line that fills, which step of how many, how long it has been, and how long the
 * last ones took here (Michele, 2026-12-31: "something that shows the work in progress, so that one sees it moves on").
 *
 * What is done fills it for sure; the step going on fills its own part, slower and slower, and never ends it by itself: the
 * line reaches the next step only when the step is reached. It never goes back, also when the question is put right.
 */
import { useEffect, useState } from "react";
import type { EventItem } from "../api";
import type { ConversationData } from "../chat/conversation";
import { useNow, useServerOffset } from "../chat/clock";
import { clock } from "../chat/transcript";
import type { Work } from "./liveWorkState";

interface Step { id: string; name: string; state: "done" | "now" | "todo" }

/* How much of the line each step ends at. A planned question goes on with the students and the Planner. */
const ENDS = { quick: { writing: 0.55, trying: 0.92 }, planned: { writing: 0.35, trying: 0.55, students: 0.72, reading: 0.95 } } as const;
const SETTLES = 35;   // seconds in which a step fills two thirds of its part
const LAST = 5;

/* How long the last ones took on this computer, newest first; each known by when it began, so that none counts twice. */
interface Took { since: string; seconds: number }
const key = (planned: boolean) => `stack-authoring.took-${planned ? "planned" : "quick"}`;
function took(planned: boolean): Took[] {
  try {
    const kept: unknown = JSON.parse(localStorage.getItem(key(planned)) ?? "[]");
    return Array.isArray(kept) ? kept.filter((t): t is Took => typeof t?.since === "string" && t?.seconds > 0) : [];
  } catch { return []; }
}
function remember(planned: boolean, since: string, seconds: number) {
  const before = took(planned);
  if (!(seconds > 0) || before.some((t) => t.since === since)) return;
  try { localStorage.setItem(key(planned), JSON.stringify([{ since, seconds: Math.round(seconds) }, ...before].slice(0, LAST))); } catch { /* fine: said without it */ }
}

/* The builds this conversation has finished, each from its first word written to the Planner's answer: kept for the next one's line. */
export function useBuildTimes(events: EventItem[] | undefined) {
  useEffect(() => {
    let since = "", works = false;
    for (const e of events ?? []) {
      if (e.kind === "waiting" && e.waiting) {
        if (since && works && e.timestamp) remember(true, since, (Date.parse(e.timestamp) - Date.parse(since)) / 1000);
        since = ""; works = false;
      } else if (e.event === "proposing") since ||= e.timestamp ?? "";
      else if (e.event === "passed_draft") works = true;
    }
  }, [events]);
}

function inWords(seconds: number): string {
  if (seconds < 50) return "under a minute";
  const minutes = Math.round(seconds / 60);
  return minutes <= 1 ? "about a minute" : `about ${minutes} minutes`;
}

/* "your last 3 took about 2 minutes": the middle one, which one long day doesn't move. */
function usual(lasted: number[], planned: boolean): string {
  if (!lasted.length) return planned ? "usually two to five minutes" : "usually one to three minutes";
  const middle = inWords([...lasted].sort((a, b) => a - b)[Math.floor(lasted.length / 2)]);
  return lasted.length === 1 ? `your last one took ${middle}` : `your last ${lasted.length} took ${middle}`;
}

/* `reviewed`: a planned question, which the students and the Planner look at before it is shown. */
export function HowFar({ sitting, work, steps, reviewed = false }: { sitting: ConversationData; work: Work; steps: Step[]; reviewed?: boolean }) {
  const now = useNow(true) + useServerOffset(sitting.state ?? null);
  const began = work.since ? Date.parse(work.since) : NaN;
  const over = !reviewed && work.passed !== null;
  const worksAt = work.worksAt ? Date.parse(work.worksAt) : NaN;
  const ends: Record<string, number> = reviewed ? ENDS.planned : ENDS.quick;
  const order = Object.keys(ends);
  const going = [...steps].reverse().find((s) => s.state === "now" && s.id in ends)?.id
    ?? order.find((id) => steps.find((s) => s.id === id)?.state !== "done") ?? order[order.length - 1];
  const place = order.indexOf(going);
  // The furthest step reached, and when: the line doesn't go back when the Planner sends the question to the author again.
  const [reached, setReached] = useState({ since: work.since, place, at: now });
  if (reached.since !== work.since || place > reached.place) setReached({ since: work.since, place, at: now });
  const from = reached.place ? ends[order[reached.place - 1]] : 0;
  const inStep = 1 - Math.exp(-Math.max(0, now - (reached.place ? reached.at : Number.isFinite(began) ? began : reached.at)) / 1000 / SETTLES);
  const written = order[reached.place] === "writing" ? work.parts.filter((p) => p.done).length / 10 : 0;
  // It works, and its author's last touches go on: full, and still, it looked finished (Michele, 2026-12-31). Full only once it opens.
  const far = over ? ENDS.quick.trying + 0.06 * (1 - Math.exp(-Math.max(0, now - (Number.isFinite(worksAt) ? worksAt : reached.at)) / 1000 / SETTLES)) : from + (ends[order[reached.place]] - from) * Math.min(0.96, Math.max(inStep, written));

  useEffect(() => {
    if (!reviewed && work.since && Number.isFinite(worksAt)) remember(false, work.since, (worksAt - Date.parse(work.since)) / 1000);
  }, [reviewed, work.since, worksAt]);
  const [usually] = useState(() => usual(took(reviewed).map((t) => t.seconds), reviewed));
  const said = over ? "It works in STACK. Last touches, then it opens for you to change" : `Step ${reached.place + 1} of ${order.length}`;
  return (
    <div className="how-far">
      <div className="how-far__track" role="progressbar" aria-label="How far it is" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(far * 100)} aria-valuetext={said}>
        <span className="how-far__done bar-going" style={{ width: `${Math.round(far * 100)}%` }} />
      </div>
      <p className="muted small" style={{ margin: 0 }}>{said}{Number.isFinite(began) ? <> · <span className="run-pill__time">{clock((now - began) / 1000)}</span></> : null}
        {over ? "" : <> · {usually}{work.again ? ", and it is being put right once more" : ""}. You can leave this page.</>}</p>
    </div>
  );
}
