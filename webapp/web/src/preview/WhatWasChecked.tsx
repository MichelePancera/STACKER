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

/*
 * Under the line, on a draft: some of the answers STACK really tried on the variant shown. This is what a chat's file never had, and two
 * testers who wrote questions with one went back to it without having seen it (T25, T39, 2026-12-31).
 */
const asTyped = (answer: string) => answer.replace(/^ntuple(\(.*\))$/, "$1").replace(/\*/g, "·");
const notAPersons = /\b(ev|safe_op|freeof|ntuple|lambda|w)\b|%|:/;   // what only a check would type

function Examples({ said, seed }: { said: Checked; seed: number | null }) {
  const right: string[] = [], partly: string[] = [], wrong: string[] = [];
  // The author's own tests first: the ones the build adds by itself are for the engine.
  const byAPerson = [...said.tried.tests].sort((a, b) => Number(/tried by the build/.test(a.what)) - Number(/tried by the build/.test(b.what)));
  for (const test of byAPerson) {
    const one = test.on.find((o) => o.seed === seed) ?? test.on[0];
    if (!one || !one.as_expected || !one.marks.length) continue;
    const typed = one.typed.map(([, answer]) => asTyped(answer)).join("; ");
    const marks = one.marks.map((m) => Number(m.mark || 0));
    const list = marks.every((m) => m === 1) ? right : marks.every((m) => m === 0) ? wrong : partly;
    if (typed.replace(/[; ]/g, "") && typed.length <= 40 && !notAPersons.test(typed) && !list.includes(typed) && list.length < 3) list.push(typed);
  }
  const shown = ([["Full marks", right], ["Part marks", partly], ["No marks", wrong]] as const).filter(([, answers]) => answers.length);
  return shown.length ? <p className="small proof">{shown.map(([name, answers]) => <span key={name}><b>{name}</b> {answers.map((a) => <code key={a}>{a}</code>)}</span>)}</p> : null;
}

export function WhatWasChecked({ previewId, variants, atOnce, seed = null }: { previewId: string; variants: number; atOnce: boolean; seed?: number | null }) {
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
        : `${atOnce ? "STACK tried " : ""}${plural(said.tried.tests.length, "answer")} on ${said.tried.variants.length < variants ? `${said.tried.variants.length} of its ${variants} variants` : plural(said.tried.variants.length, "variant")}: ${
          right === all.length ? "all marked as expected" : `${all.length - right} of ${all.length} not marked as expected`}`;
  return (
    <>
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
    {atOnce && !open && said && good && all.length ? <Examples said={said} seed={seed} /> : null}
    </>
  );
}
