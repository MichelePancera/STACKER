/*
 * The app is working on something, and can't be taken for stuck: what it is doing now, how long it has been, and a light
 * running along the foot. One look for all of it (Michele, 2026-12-30: "make it more clear that improve is still working").
 */
import { inCents } from "../settings/models";
import { useEffect, useState, type ReactNode } from "react";

function elapsed(since: string, now: number): string {
  const s = Math.max(0, Math.round((now - new Date(since).getTime()) / 1000));
  return Number.isNaN(s) ? "" : s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s`;
}

const filled = (share: number) => Math.min(0.97, Math.max(0.03, share));

/* `cost`: what the AI has cost so far, in dollars; left out where the AI isn't at work. `share`: how much of it all is done, 0 to 1,
   where it can be counted: the foot then fills, and is never full while the work goes on. */
export function AtWork({ title, since, children, action, cost, share }: { title: string; since?: string; children?: ReactNode; action?: ReactNode; cost?: number; share?: number }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { const t = window.setInterval(() => setNow(Date.now()), 1000); return () => window.clearInterval(t); }, []);
  return (
    <section className="at-work" aria-label="At work">
      <div className="at-work__row">
        <span className="at-work__orb" aria-hidden="true"><i /><i /><i /></span>
        <div className="grow stack-xs">
          <h2 className="t-h2" role="status">{title}</h2>
          {children}
        </div>
        {cost !== undefined ? <span className="small"><b>{inCents(cost)}</b> so far</span> : null}
        {since ? <span className="at-work__time small" aria-hidden="true">{`${elapsed(since, now)} so far`}</span> : null}
        {action}
      </div>
      {share === undefined ? <span className="bar-going" aria-hidden="true" />
        : <div className="at-work__track" role="progressbar" aria-label="How much of it is done" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(filled(share) * 100)}>
          <span className="bar-going" style={{ width: `${filled(share) * 100}%` }} /></div>}
    </section>
  );
}

/* Where one is on a short road, always whole: what is behind, what is now, what comes. */
export function Stages({ names, at, label }: { names: string[]; at: number; label: string }) {
  return (
    <ol className="stages" aria-label={label}>
      {names.map((name, i) => (
        <li key={name} className={i < at ? "is-done" : i === at ? "is-now" : ""} aria-current={i === at ? "step" : undefined}>
          <span className="stages__n" aria-hidden="true">{i < at ? "✓" : i + 1}</span>{name}
          <span className="sr-only">{i < at ? " (done)" : i === at ? " (now)" : " (not yet)"}</span>
        </li>
      ))}
    </ol>
  );
}
