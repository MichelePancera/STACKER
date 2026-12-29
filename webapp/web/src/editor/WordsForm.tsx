/*
 * "Just the words" (2026-12-29): what students read, in the order they meet it, and nothing else: the text, the right
 * answer (a tester changed the text of a copy, and the old answer went on marking it), what each answer is told, the worked solution, the name. For whoever wants to change a sentence and doesn't dare open a form of ten
 * sections (a blind tester's words: "I can't fix a word myself with confidence"). The same edit as the whole form's
 * (pages/EditorPage.tsx): it writes the same sections, so the preview, Undo, Save draft and Add to bank are the same.
 */
import { useRef, useState } from "react";
import type { PrtNode, QuestionSettings } from "../api";
import { Button } from "../components/ui";
import { isChanged, nameIn, type Box, type EditAction } from "./editState";
import { usePrtForm } from "./forms";
import type { SettingsEdit } from "./SettingsForm";
import { SettingField } from "./SettingsForm";
import { CommitInput, Field } from "./fields";
import { rightAnswer } from "./words";

const PARAGRAPHS = /^(?:\s*<p>(?:(?!<\/?p\b)[\s\S])*<\/p>)+\s*$/;

/* Text that is only paragraphs is shown without its <p>; any other HTML is shown as it is written. */
export const toPlain = (html: string) => !PARAGRAPHS.test(html) ? html
  : [...html.matchAll(/<p>([\s\S]*?)<\/p>/g)].map((m) => m[1].trim()).join("\n\n");
export const fromPlain = (plain: string) => plain.split(/\n{2,}|\n(?=[ \t]*\[\[input:)/).map((p) => p.trim()).filter(Boolean).map((p) => `<p>${p}</p>`).join("\n");

/* A box of words. What nobody touched stays exactly as the file has it, its spaces and line breaks included. */
function Words({ id, label, value, onType, onLeave, rows = 2, hint }: {
  id: string; label: string; value: string; onType: (html: string) => void; onLeave?: (before: string) => void; rows?: number; hint?: string;
}) {
  const wrapped = useRef(!value.trim() || PARAGRAPHS.test(value));
  const [shown, setShown] = useState({ html: value, plain: toPlain(value) });
  // Changed from outside (an undo, the plain form): follow it. The box's own echo keeps the text as typed.
  if (shown.html !== value) {
    wrapped.current = !value.trim() || PARAGRAPHS.test(value);
    setShown({ html: value, plain: toPlain(value) });
  }
  const entered = useRef(value);
  const lines = shown.plain.split("\n").reduce((n, line) => n + Math.max(1, Math.ceil(line.length / 80)), 0);
  return (
    <div className="stack-s">
      <label className="label" htmlFor={id}>{label}</label>
      <textarea id={id} className="textarea" value={shown.plain} rows={Math.min(20, Math.max(rows, lines))} aria-describedby={hint ? `${id}-hint` : undefined}
        onFocus={() => { entered.current = value; }}
        onChange={(e) => {
          const plain = e.target.value, html = wrapped.current ? fromPlain(plain) : plain;
          setShown({ html, plain });
          onType(html);
        }}
        onBlur={() => onLeave?.(entered.current)} />
      {hint ? <p className="hint" id={`${id}-hint`}>{hint}</p> : null}
    </div>
  );
}

/* Which answers a message is for, in words: a tester read "Told when not: ans1 matches ta1 (AlgEquiv)" and stopped (2026-12-29). */
function whoIsTold(node: PrtNode, which: "true" | "false", nodes: PrtNode[]) {
  const branch = node[which];
  if (which === "true" && Number(branch.score || branch.default_score) >= 1) return "A right answer is told";
  if (which === "false" && branch.next === null && nodes.filter((n) => n.false.next === null).length === 1) {
    return nodes.some((n) => n.true.feedback.trim() && Number(n.true.score || n.true.default_score) < 1) ? "Any other wrong answer is told" : "A wrong answer is told";
  }
  const what = node.description.trim() || `the answer is like ${node.tans}`;
  return which === "true" ? `Told when: ${what}` : `Told when not: ${what}`;
}

/* What one tree tells: a box for each message it has. The tree is read by the server's form, as in the whole form. */
function Messages({ name, body, onChange, many }: { name: string; body: string; onChange: (body: string) => void; many: boolean }) {
  const { form, error, apply } = usePrtForm(name, body, onChange);
  const timer = useRef<number | undefined>(undefined);
  // What is typed here, shown while the server's form catches up: typing never waits for an answer. `on` is the message it
  // was typed over: once the form holds something else again (an undo), that wins.
  const [typed, setTyped] = useState<Record<string, { html: string; on: string }>>({});
  if (!body.trim()) return null;
  if (error) return <p className="hint">{name} can't be shown here: open All the fields.</p>;
  if (!form) return <p className="muted small" role="status"><span className="spinner" aria-hidden="true" /> Reading…</p>;
  const rows = form.nodes.flatMap((node, index) => (["true", "false"] as const)
    .filter((which) => node[which].feedback.trim() || typed[`${index}${which}`] !== undefined).map((which) => ({ node, index, which })));
  const nowIn = (key: string, kept: string) => {
    const mine = typed[key];
    return mine && (kept === mine.on || kept.trim() === mine.html.trim()) ? mine.html : kept;
  };
  const send = (index: number, which: "true" | "false", html: string) => {
    window.clearTimeout(timer.current);
    apply({ kind: "node", index, attr: `${which}feedback`, value: html });
  };
  return (
    <>
      {many ? <p className="eyebrow">{`Messages of ${name}`}</p> : null}
      {rows.length ? rows.map(({ node, index, which }) => {
        const key = `${index}${which}`;
        return (
          <Words key={key} id={`words-${name}-${key}`} label={whoIsTold(node, which, form.nodes)} value={nowIn(key, node[which].feedback)}
            onType={(html) => {
              setTyped((all) => ({ ...all, [key]: { html, on: node[which].feedback } }));
              window.clearTimeout(timer.current);
              timer.current = window.setTimeout(() => send(index, which, html), 600);
            }}
            onLeave={() => { const html = nowIn(key, node[which].feedback); if (html.trim() !== node[which].feedback.trim()) send(index, which, html); }} />
        );
      }) : <p className="hint">No message of its own: students only read whether it is right.</p>}
      {rows.some((r) => r.which === "false") ? null : (
        <div><Button size="sm" icon="plus" onClick={() => {
          // The wrong answer nothing more is asked about: the first "false" that ends the marking.
          const index = Math.max(0, form.nodes.findIndex((node) => node.false.next === null));
          setTyped((all) => ({ ...all, [`${index}false`]: { html: "", on: form.nodes[index].false.feedback } }));
        }}>A message for a wrong answer</Button></div>
      )}
    </>
  );
}

const ABOVE: Record<string, [string, string]> = {
  prtcorrect: ["Above, for a right answer", "Correct answer, well done."],
  prtpartiallycorrect: ["Above, for a partly right answer", "Your answer is partially correct."],
  prtincorrect: ["Above, for a wrong answer", "Incorrect answer."],
};

export function WordsForm({ boxes, prts, settings, edit, dispatch, name }: {
  boxes: Box[]; prts: Box[]; settings: QuestionSettings; edit: SettingsEdit; dispatch: (action: EditAction) => void; name?: string;
}) {
  const section = (label: string) => boxes.find((b) => b.label === label);
  const text = section("QUESTIONTEXT"), solution = section("GENERALFEEDBACK");
  const typeInto = (label: string) => (body: string) => dispatch({ type: "type", label, body });
  const leave = (label: string) => (before: string) => dispatch({ type: "record", label, before });
  const trees = prts.filter((p) => p.body.trim());
  const inputs = boxes.filter((b) => nameIn(b.label, "INPUT"));
  return (
    <div className="stack-l words-form" aria-label="Just the words">
      <section className="card stack-s">
        {text ? <Words id="words-text" label="What students read" rows={3} value={text.body} onType={typeInto(text.label)} onLeave={leave(text.label)}
          hint="Leave anything in [[ ]], {@ @} or \( \) as it is: the answer boxes, the numbers that change, the maths." /> : null}
      </section>
      {trees.length && inputs.length ? (
        <section className="card stack-s">
          {inputs.map((input) => {
            const n = nameIn(input.label, "INPUT");
            const answer = rightAnswer(section("QUESTIONVARIABLES")?.body ?? "", input, trees.map((t) => t.body));
            const label = inputs.length > 1 ? `The right answer in ${n}` : "The right answer";
            return answer ? (
              <Field key={n} label={label} hint="Answers are marked by comparing with it. Written as students type it: 3*x^2.">
                {(id, d) => <CommitInput id={id} describedBy={d} mono value={answer.value}
                  onCommit={(v) => { if (v.trim()) dispatch({ type: "change", ...answer.with(v) }); }} />}
              </Field>
            ) : <p className="hint" key={n}><b>{label}</b> is worked out in more than one step: if you change what is asked, change it in All the fields.</p>;
          })}
        </section>
      ) : null}
      {trees.length ? (
        <section className="card stack">
          <h2 className="t-h3">What an answer is told</h2>
          {trees.map((p) => {
            const n = nameIn(p.label, "PRT");
            return <Messages key={p.label} name={n} body={p.body} many={trees.length > 1} onChange={(body) => dispatch({ type: "change", label: p.label, body })} />;
          })}
          <details><summary className="small">What STACK says above each message</summary>
            <div className="stack">
              {settings.standard_feedback.map((o) => {
                const own = edit.get(o.key) ?? o.value;
                const [label, stacks] = ABOVE[o.key] ?? [o.label, ""];
                return own === null || own === undefined ? (
                  <div className="row-s" key={o.key}><span className="small"><b>{label}:</b> “{stacks}”</span>
                    <Button size="sm" kind="quiet" onClick={() => edit.set(o.key, stacks)}>Change it</Button>
                    <Button size="sm" kind="quiet" onClick={() => edit.set(o.key, "")}>Say nothing</Button></div>
                ) : <Words key={o.key} id={`words-${o.key}`} label={`${label}${own ? "" : " (says nothing)"}`} rows={1} value={own} onType={(html) => edit.set(o.key, html)} />;
              })}
            </div>
          </details>
        </section>
      ) : null}
      {solution ? (
        <section className="card stack-s">
          <Words id="words-solution" label="Worked solution" rows={3} value={solution.body} onType={typeInto(solution.label)} onLeave={leave(solution.label)}
            hint={isChanged(solution) ? undefined : "Shown after answering."} />
        </section>
      ) : null}
      {name === undefined ? null : <section className="card stack-s"><SettingField label="Question name" name="name" value={name} edit={edit} /></section>}
    </div>
  );
}
