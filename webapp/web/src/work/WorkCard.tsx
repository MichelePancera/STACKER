/*
 * One line of work waiting or in progress (docs/ui_restructure.md section 6.1): the Waiting
 * box on Questions and To do's "Waiting for you" draw the same line, from work/waiting.ts.
 * Its words, a small "On GitHub" link when it lives there, and one verb that takes you on
 * (next/actions.json), filled when it is the first line. "Carry on with the AI" starts the
 * Planner on the draft here (work/carryOn.ts); every other verb is a link.
 */
import { useState, type ReactNode } from "react";
import { verbLabel } from "../components/nextActions";
import { Button, Icon } from "../components/ui";
import { useCarryOnWithAI } from "./carryOn";
import { OnGitHub } from "./parts";
import type { WorkLine } from "./waiting";

export function WorkCard({ line, bank, filled, extra }:
  { line: WorkLine; bank: string; filled?: boolean; extra?: ReactNode }) {
  const carryOn = useCarryOnWithAI();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const kind = filled ? "primary" : "secondary";
  const draft = line.draft;
  const action = line.verb === "carry_on_with_ai" && draft ? (
    <Button size="sm" kind={kind} icon="chat" loading={busy} loadingLabel="Starting…"
      onClick={() => {
        setBusy(true);
        setProblem("");
        carryOn(bank, draft.branch, draft.path).then((refused) => { if (refused) setProblem(refused); }).finally(() => setBusy(false));
      }}>{verbLabel(line.verb)}</Button>
  ) : (
    <Button size="sm" kind={kind} to={line.href}>{verbLabel(line.verb)}</Button>
  );
  return (
    <div className={`work-card work-card--${line.kind}`}>
      <span className="work-card__text">{line.text}</span>
      {line.url ? <OnGitHub url={line.url} number={line.number} /> : null}
      <span className="work-card__actions">{action}{extra}</span>
      {problem ? <span className="field-error small work-card__problem" role="alert"><Icon name="alert" /><span>{problem}</span></span> : null}
    </div>
  );
}
