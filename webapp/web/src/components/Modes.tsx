/*
 * How it should work: Quick, Careful, Small steps or Analyze (Michele, 2026-12-29: "all of this should be
 * extremely clear and available to the users, the UI is getting crowded").
 *
 * One choice, drawn the same wherever something is asked of the AI: the Overview's box, + New question, Change
 * with the AI (ModePicker), and beside the chat's Send (ModeSelect). It goes with that request (agents/modes.py);
 * the one picked last is picked again. Quick at first: something to look at in a minute.
 *
 * A mode is "lightning" or a pipeline's name. Ben Davies's and the person's own pipelines are under "More": they
 * are read from the server only when it is opened, or when one of them is the one picked.
 */
import { useEffect, useState, useSyncExternalStore } from "react";
import { api } from "../api";
import { Icon } from "./ui";

/* The first two were Lightning and Deep: every tester of 2026-12-29 listed them among the words not understood. `short`: two words more on the
   button, for a name that doesn't say it all. */
export interface Mode { id: string; name: string; says: string; short?: string }

export const LIGHTNING = "lightning";
export const ANALYZE = "analysis";

export const MODES: Mode[] = [
  { id: LIGHTNING, name: "Quick", says: "At once: it writes, changes or answers, and STACK checks it. About a minute, or several questions side by side." },
  { id: "standard", name: "Careful", says: "The same with more care: a plan, practice students who try it, a review. 3 to 10 minutes." },
  { id: "small_steps", name: "Small steps", short: "small models", says: "Like Careful, for small, cheap models: they fill in one short form, and code writes the question from it. New." },
  { id: ANALYZE, name: "Analyze", short: "check questions", says: "Checks a group of questions: a report on what is wrong and what is missing, then the fixes you choose." },
];

const KEY = "stack-authoring.mode";
const heard = new Set<() => void>();
export const pickedMode = () => localStorage.getItem(KEY) ?? LIGHTNING;

export function pickMode(id: string) {
  localStorage.setItem(KEY, id);
  heard.forEach((tell) => tell());
}

const listen = (tell: () => void) => { heard.add(tell); return () => { heard.delete(tell); }; };

/* The mode picked, everywhere the same; `without`: one that makes no sense here (then Quick). */
export function useMode(without?: string): [string, (id: string) => void] {
  const mode = useSyncExternalStore(listen, pickedMode);
  return [mode === without ? LIGHTNING : mode, pickMode];
}

/* The other pipelines there are, once asked for. */
function useOthers(wanted: boolean): Mode[] | null {
  const [others, setOthers] = useState<Mode[] | null>(null);
  useEffect(() => {
    if (!wanted || others) return;
    api.agents().then((a) => setOthers(a.pipelines.filter((p) => !MODES.some((m) => m.id === p.name))
      .map((p) => ({ id: p.name, name: p.title, says: p.description, short: !p.ours ? "yours" : undefined }))), () => setOthers([]));
  }, [wanted, others]);
  return others;
}

const isOurs = (id: string) => MODES.some((m) => m.id === id);

/* `few`: without More, where there is room for one thing (the Overview): other pipelines are picked on New question, and stay picked. */
export function ModePicker({ without, few, label = "How should it work?" }: { without?: string; few?: boolean; label?: string }) {
  const [mode, setMode] = useMode(without);
  const [more, setMore] = useState(false);
  const others = useOthers(more || !isOurs(mode));
  const shown = [...MODES.filter((m) => m.id !== without), ...(more || !isOurs(mode) ? others ?? [] : [])];
  const now = shown.find((m) => m.id === mode);
  const step = (by: number) => setMode(shown[(Math.max(0, shown.findIndex((m) => m.id === mode)) + by + shown.length) % shown.length].id);
  return (
    <div className="modes">
      <div className="modes__row" role="radiogroup" aria-label={label}
        onKeyDown={(e) => {
          const by = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
          if (!by) return;
          e.preventDefault();
          step(by);
          const group = e.currentTarget;
          window.setTimeout(() => group.querySelector<HTMLElement>('[aria-checked="true"]')?.focus(), 0);
        }}>
        {shown.map((m) => (
          <button type="button" role="radio" key={m.id} className="mode" aria-checked={m.id === mode} tabIndex={m.id === mode ? 0 : -1}
            onClick={() => setMode(m.id)}>{m.id === LIGHTNING ? <Icon name="bolt" /> : null}{m.name}{m.short ? <span className="mode__short">{m.short}</span> : null}</button>
        ))}
        {few || more || !isOurs(mode) ? null : <button type="button" className="mode mode--more" onClick={() => setMore(true)}>More…</button>}
      </div>
      <p className="small muted" role="status">{now?.says ?? ""}</p>
    </div>
  );
}

const PLAN_FIRST = "stack-authoring.plan-first";

/* Whether the plan is agreed before anything is written: yes, unless the person said otherwise the last time. */
export function usePlanFirst(): [boolean, (on: boolean) => void] {
  const [on, setOn] = useState(localStorage.getItem(PLAN_FIRST) !== "no");
  return [on, (now) => { setOn(now); localStorage.setItem(PLAN_FIRST, now ? "yes" : "no"); }];
}

export function PlanFirst({ on, onChange }: { on: boolean; onChange: (on: boolean) => void }) {
  return (
    <label className="row-s"><input type="checkbox" checked={on} onChange={(e) => onChange(e.target.checked)} />
      <span>Show me the plan first, and wait for me</span></label>
  );
}

/* The same choice in one line, beside the chat's Send. */
export function ModeSelect() {
  const [mode, setMode] = useMode();
  const others = useOthers(!isOurs(mode));
  const all = [...MODES, ...(others ?? [])];
  return (
    <select className="mode-select" aria-label="How should it work?" value={mode} title={all.find((m) => m.id === mode)?.says}
      onChange={(e) => setMode(e.target.value)}>
      {all.map((m) => <option key={m.id} value={m.id}>{m.id === LIGHTNING ? "⚡ " : ""}{m.name}{m.short ? `, ${m.short}` : ""}</option>)}
    </select>
  );
}
