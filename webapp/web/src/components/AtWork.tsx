/*
 * The app is working on something, and can't be taken for stuck: what it is doing now, how long it has been, and a light
 * running along the foot. One look for all of it (Michele, 2026-12-30: "make it more clear that improve is still working").
 */
import { useEffect, useState, type ReactNode } from "react";

function elapsed(since: string, now: number): string {
  const s = Math.max(0, Math.round((now - new Date(since).getTime()) / 1000));
  return Number.isNaN(s) ? "" : s < 60 ? `${s} s` : `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s`;
}

export function AtWork({ title, since, children, action }: { title: string; since?: string; children?: ReactNode; action?: ReactNode }) {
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
        {since ? <span className="at-work__time small" aria-hidden="true">{elapsed(since, now)}</span> : null}
        {action}
      </div>
      <span className="bar-going" aria-hidden="true" />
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
