/*
 * Similar questions found in the banks (Michele, 2026-11-26: "so the person can see the plan and
 * the question that come from the banks, change them by hand, or say exactly what to change
 * after looking at them"). When the Planner finds questions close to what was asked (its
 * similar_shown record, chat/transcript.ts's similarOf), the AI page shows them as cards, and the
 * person chooses:
 *
 *   - Start from this: its plan becomes the draft, to change with the Planner; the AI author then
 *     starts from its question and changes what the plan changed.
 *   - Build it as it is: its plan and its question both; it is built with every check, then in
 *     the review it is added as it is, or changed (Ask for changes, Edit by hand).
 *   - None of these: the Planner carries on without them.
 *
 * Each button sends a chat message the server reads exactly ([[start_from:<id>]], ...); the chat
 * shows it as a sentence ("You chose to start from “…”."). Each card shows where its question comes
 * from, why it fits and how it differs, its plan (folded), and its question in the page's own
 * preview (See the question), when it is on this computer.
 *
 * Once the person chose, or a plan was saved after the cards came, they fold to one line that says
 * what was chosen; opened, the same cards again, to read only.
 */
import { useState } from "react";
import type { Command } from "../api";
import { verbLabel } from "../components/nextActions";
import { Button, Icon } from "../components/ui";
import { planSections, similarChoiceMessage, type SimilarCandidate, type SimilarChoiceKind, type SimilarSet } from "./transcript";

/* The folded line: what became of the cards. */
function foldedLine(set: SimilarSet): string {
  const title = set.choice?.candidate?.title;
  switch (set.choice?.kind) {
    case "start_from": return title ? `you started from “${title}”` : "you started from one of them";
    case "build_as_is": return title ? `you chose to build “${title}” as it is` : "you chose to build one of them as it is";
    case "none": return "you chose none";
    default: return "you carried on without them";
  }
}

export function SimilarQuestions({ set, canChoose, send, looking, onLook, backLabel }: {
  set: SimilarSet;
  /* The Planner waits for the person's answer: the server takes a choice only then. */
  canChoose: boolean;
  send: (command: Command) => Promise<string | null>;
  /* The candidate shown in the page's preview (its id), and the way to show one (null: the draft again). */
  looking: string | null;
  onLook: (id: string | null) => void;
  /* What the preview goes back to when a card's question is put away: "Back to the draft", or "Hide it" before there is one. */
  backLabel: string;
}) {
  const [busy, setBusy] = useState("");
  const [problem, setProblem] = useState("");
  const choose = (kind: SimilarChoiceKind, id = "") => {
    setBusy(`${kind}:${id}`);
    setProblem("");
    send({ type: "reply", text: similarChoiceMessage(kind, id) }).then((refused) => {
      setBusy("");
      if (refused) setProblem(refused);
    });
  };
  const n = set.candidates.length;
  const cards = (readOnly: boolean) => (
    <ol className="similar__list">
      {set.candidates.map((c, i) => (
        <SimilarCard key={c.id} candidate={c} readOnly={readOnly} first={i === 0}
          canChoose={canChoose && !busy} busy={busy} choose={choose}
          looking={looking === c.id} backLabel={backLabel} onLook={() => onLook(looking === c.id ? null : c.id)} />
      ))}
    </ol>
  );

  if (set.settled) {
    return (
      <details className="fold fold--boxed fold--surface similar-fold">
        <summary>Similar questions: {foldedLine(set)}</summary>
        <div className="similar similar--past">{cards(true)}</div>
      </details>
    );
  }
  return (
    <section className="similar" aria-labelledby="similar-title">
      <div className="similar__head">
        <h2 id="similar-title" className="t-h3">{n === 1 ? "A similar question in the banks" : `${n} similar questions in the banks`}</h2>
        <p className="muted small">Look at {n === 1 ? "it" : "each one"}: its plan, and the question as students see it. Then choose, or say in the chat exactly what you'd change.</p>
      </div>
      {cards(false)}
      <div className="similar__none">
        <Button size="sm" kind="quiet" disabled={!canChoose || !!busy} loading={busy === "none:"} loadingLabel="Sending…"
          onClick={() => choose("none")}>{verbLabel("none_of_these")}</Button>
        <span className="hint">The Planner carries on without them.</span>
      </div>
      {!canChoose && !busy ? <p className="hint" role="status">You can choose as soon as the Planner waits for you.</p> : null}
      {problem ? <span className="field-error small" role="alert"><Icon name="alert" /><span>{problem}</span></span> : null}
    </section>
  );
}

function SimilarCard({ candidate: c, readOnly, first, canChoose, busy, choose, looking, onLook, backLabel }: {
  candidate: SimilarCandidate; readOnly: boolean; first: boolean; canChoose: boolean; busy: string;
  choose: (kind: SimilarChoiceKind, id: string) => void; looking: boolean; onLook: () => void; backLabel: string;
}) {
  // The plan in plain words, as the plan card shows it: parts saying only "(none)" left out.
  const sections = planSections(c.plan).filter(([, body]) => body && body.toLowerCase() !== "(none)");
  const differs = c.differs.trim();
  return (
    <li className={`card similar-card${looking ? " is-looking" : ""}`} aria-label={c.title}>
      <h3 className="similar-card__title">{c.title}</h3>
      {c.where ? <p className="muted small similar-card__where">From {c.where}
        {c.quality ? <> · rough quality {c.quality} of 5</> : null}</p> : null}
      {c.why.trim() ? <p className="similar-card__line"><span className="similar-card__label">Why it fits:</span> {c.why}</p> : null}
      {differs ? (
        <p className="similar-card__line"><span className="similar-card__label">How it differs:</span>{" "}
          {differs.toLowerCase().replace(/[.!]$/, "") === "nothing" ? "nothing: it is what you asked for." : differs}</p>
      ) : null}
      <div className="similar-card__look">
        {sections.length ? (
          <details className="fold similar-card__plan">
            <summary>Its plan<span className="plan-card__count">· {sections.length === 1 ? "1 part" : `${sections.length} parts`}</span></summary>
            <div className="fold__body">
              {sections.map(([label, body], i) => (
                <div key={i} className="plan-card__section">
                  <h4 className="eyebrow">{label}</h4>
                  <p className="plan-card__text">{body}</p>
                </div>
              ))}
            </div>
          </details>
        ) : <p className="muted small">It has no plan to show.</p>}
        {c.xml ? (
          <Button size="sm" kind="quiet" icon="eye" onClick={onLook} expanded={looking}>
            {looking ? backLabel : "See the question"}
          </Button>
        ) : <p className="muted small">Its question isn't on this computer, so it can't be shown here.</p>}
      </div>
      {readOnly ? null : (
        <div className="similar-card__choices">
          <div className="similar-choice">
            <Button size="sm" kind={first ? "primary" : "secondary"} disabled={!canChoose} loading={busy === `start_from:${c.id}`}
              loadingLabel="Sending…" onClick={() => choose("start_from", c.id)}>{verbLabel("start_from_this")}</Button>
            <span className="hint">Its plan becomes your draft, to change with the Planner. The AI author then changes its question to match.</span>
          </div>
          <div className="similar-choice">
            <Button size="sm" disabled={!canChoose} loading={busy === `build_as_is:${c.id}`}
              loadingLabel="Sending…" onClick={() => choose("build_as_is", c.id)}>{verbLabel("build_as_is")}</Button>
            <span className="hint">Its plan and its question, built with every check. In the review, add it as it is or change it.</span>
          </div>
        </div>
      )}
    </li>
  );
}
