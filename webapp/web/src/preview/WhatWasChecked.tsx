/*
 * "What was checked", first of the folds under a question's preview: one line that says what STACK tried and how it came out,
 * and, opened, each answer on each variant (work/TestsTried.tsx). "It passed" left seven lecturers asking what had been checked,
 * and testing everything again themselves (2026-12-30). A draft is checked as it shows; a question already in the bank, when
 * this is opened. STACK does it, no AI: the line says what was tried, never that the question is right.
 */
import { useEffect, useState } from "react";
import { api, type ApiError } from "../api";
import { plural } from "../bankData";
import { Icon } from "../components/ui";
import { TestsTried } from "../work/TestsTried";

type Checked = Awaited<ReturnType<typeof api.checked>>;

export function WhatWasChecked({ previewId, variants, atOnce }: { previewId: string; variants: number; atOnce: boolean }) {
  const [open, setOpen] = useState(false);
  const [found, setFound] = useState<{ id: string; said?: Checked; problem?: string } | null>(null);
  const wanted = open || atOnce;
  useEffect(() => {
    if (!wanted) return;
    let live = true;
    api.checked(previewId).then((said) => { if (live) setFound({ id: previewId, said }); },
      (e: ApiError) => { if (live) setFound({ id: previewId, problem: e.detail }); });
    return () => { live = false; };
  }, [wanted, previewId]);
  const now = found?.id === previewId ? found : null;
  const said = now?.said;
  const all = said?.tried.tests.flatMap((t) => t.on) ?? [];
  const right = all.filter((one) => one.as_expected).length;
  const good = !!said && !said.unreachable && said.passed && right === all.length;
  const line = !now ? (wanted ? "STACK is checking it…" : "the answers STACK tried, and what each got")
    : !said || said.unreachable ? "STACK isn't answering, so nothing was checked now"
      : !all.length ? (said.passed ? "it works in STACK; it has no question tests, so no answer was tried" : "STACK found a problem")
        : `${plural(said.tried.tests.length, "answer")} on ${said.tried.variants.length < variants ? `${said.tried.variants.length} of its ${variants} variants` : plural(said.tried.variants.length, "variant")}: ${
          right === all.length ? "all marked as expected" : `${all.length - right} of ${all.length} not marked as expected`}`;
  return (
    <details className="fold fold--boxed" open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>What was checked <span className="fold__sum" role="status">{said && !said.unreachable ? <Icon name={good ? "check" : "alert"} /> : null} {line}</span></summary>
      <div className="fold__body stack-s">
        {now?.problem ? <p className="field-error small">{now.problem}</p> : null}
        {said && !said.passed && said.messages.length ? <ul className="small">{said.messages.map((m, i) => <li key={i}>{m}</li>)}</ul> : null}
        {said && all.length ? <TestsTried tried={said.tried} opened /> : null}
        {said && !said.unreachable ? <p className="hint">{all.length ? "These are the question's own tests, and only these: they show how it marks, not that its mathematics is right. Try the answers you would worry about below."
          : "Try several answers below, or add question tests in Edit: STACK then runs them at every check."}</p> : null}
      </div>
    </details>
  );
}
