/*
 * One potential response tree, laid out like Moodle's form (mockup screens/editor.js,
 * prtSection): the tree's settings, the drawing, the node table (the main way to read a
 * tree and to open a node), the open node's form, and Add node / Delete this tree.
 *
 * Everything comes from the server's form (agents/prt_form.py through /api/forms/prt):
 * each change is sent there and comes back as the tree's new text, which goes into the
 * editor's box for this section (so Undo, the preview and Save work on text, as before).
 *
 * Node descriptions (D3, decided 2026-10-07): one quiet line under the drawing says how many
 * nodes have none. Never a warning per node, never a block.
 */
import { useState } from "react";
import type { PrtForm, PrtNode } from "../api";
import { Button, Dialog, ErrorCard } from "../components/ui";
import { Choice, CodeBox, CommitInput, CommitTextarea, Field } from "./fields";
import { usePrtForm } from "./forms";
import { PrtTree } from "./PrtTree";
import { formWords } from "./words";

interface Props {
  name: string;
  body: string;
  /* A change made through the form: recorded at once as one undo step. */
  onChange: (body: string) => void;
  /* Typing in the plain box (when the text doesn't read as a tree). */
  onType: (body: string) => void;
  onLeave: (before: string) => void;
  /* The penalty a node charges when its own is left empty: the question's (house rule: 0). */
  questionPenalty: string;
}

export function PrtSection({ name, body, onChange, onType, onLeave, questionPenalty }: Props) {
  const { form, error, changeError, apply } = usePrtForm(name, body, onChange);
  const [open, setOpen] = useState(0);
  const [confirmDelete, setConfirmDelete] = useState(false);

  if (!body.trim()) {
    return <p className="hint">This tree is deleted. Undo brings it back; Save draft makes it final.</p>;
  }
  if (error) {
    // The text doesn't read as a tree (half-typed, or written by hand): the plain box, to repair it.
    return (
      <div className="stack-s">
        <p className="field-warn">{formWords(error)} Here is its text, to repair it:</p>
        <CodeBox value={body} onType={onType} onLeave={onLeave} label={`Potential response tree ${name}, as text`} />
      </div>
    );
  }
  if (!form) return <p className="muted small" role="status"><span className="spinner" aria-hidden="true" /> Reading the tree…</p>;

  const position = Math.min(open, form.nodes.length - 1);
  const node = form.nodes[position];
  const k = form.undescribed.length, n = form.nodes.length;
  const quietLine = !k ? "" : k === 1 && n === 1 ? "This node has no description, so the drawing shows its answer test instead."
    : k === n ? "No node has a description yet, so the drawing shows each node's answer test instead."
      : `${k} of ${n} nodes have no description, so the drawing shows their answer test instead.`;

  return (
    <div className="stack">
      {changeError ? <ErrorCard title="That change wasn't made." safe={<>The tree is as it was. {formWords(changeError)}</>} /> : null}
      <div className="grid-form">
        <Field label="Question value">{(id) => (
          <CommitInput id={id} mono value={form.settings.value} placeholder="1"
            onCommit={(v) => apply({ kind: "setting", attr: "value", value: v })} />)}
        </Field>
        <Field label="Auto-simplify">{(id) => (
          <Choice id={id} value={form.settings.autosimplify} options={[["1", "Yes"], ["0", "No"]]}
            onChange={(v) => apply({ kind: "setting", attr: "autosimplify", value: v })} />)}
        </Field>
        <Field label="PRT feedback style">{(id) => (
          <Choice id={id} value={form.settings.feedbackstyle} options={form.feedback_styles}
            onChange={(v) => apply({ kind: "setting", attr: "feedbackstyle", value: v })} />)}
        </Field>
      </div>
      <Field label="Feedback variables" hint="Calculations made from the student's answer before the tests, in Maxima." optional>
        {(id, d) => <CommitTextarea id={id} describedBy={d} value={form.settings.feedbackvariables} rows={2} syntax="cas"
          onCommit={(v) => apply({ kind: "setting", attr: "feedbackvariables", value: v })} />}
      </Field>

      <div className="stack-s">
        <div className="spread">
          <span className="label">The tree</span>
          <span className="muted small">T: solid green, F: dashed red, each with the score change it makes. Beside each node: its description, or its answer test.</span>
        </div>
        <PrtTree nodes={form.tree.nodes} open={position} onOpen={setOpen} />
        {form.unreachable.length ? (
          <p className="field-warn">Nothing leads to node {form.unreachable.join(", node ")}: it is hatched in the drawing until a Next points to it.</p>
        ) : null}
        {quietLine ? <p className="hint">{quietLine}</p> : null}
      </div>

      <NodeTable form={form} open={position} onOpen={setOpen} />
      {node ? <NodeForm form={form} node={node} position={position} prtName={name}
        apply={(change) => { if (change.kind === "add_node") setOpen(position); apply(change); }}
        questionPenalty={questionPenalty} onDeleted={() => setOpen(Math.max(0, position - 1))} /> : null}

      <div className="spread">
        <Button size="sm" icon="plus" onClick={() => { apply({ kind: "add_node" }); setOpen(form.nodes.length); }}>Add node</Button>
        <Button kind="quiet" size="sm" icon="trash" onClick={() => setConfirmDelete(true)}>Delete this tree…</Button>
      </div>
      {confirmDelete ? (
        <Dialog title={`Delete ${name}?`} onClose={() => setConfirmDelete(false)}
          foot={<>
            <Button onClick={() => setConfirmDelete(false)}>Keep it</Button>
            <Button kind="danger" onClick={() => { setConfirmDelete(false); onChange(""); }}>Delete the tree</Button>
          </>}>
          <p>Its <code>[[feedback:{name}]]</code> tag stays in the question text until you remove it. Undo brings the tree back until you save.</p>
        </Dialog>
      ) : null}
    </div>
  );
}

const branchText = (b: PrtNode["true"]) =>
  `${b.scoremode} ${b.score || b.default_score} · ${b.next === null ? "stop" : `node ${b.next + 1}`}`;

function NodeTable({ form, open, onOpen }: { form: PrtForm; open: number; onOpen: (i: number) => void }) {
  return (
    <div className="table-wrap">
      <table className="dtable dtable--nodes">
        <caption className="sr-only">The tree's nodes</caption>
        <thead><tr>
          <th scope="col">#</th><th scope="col">Description</th><th scope="col">Answer test</th><th scope="col">SAns</th>
          <th scope="col">TAns</th><th scope="col">If true</th><th scope="col">If false</th><th scope="col">Feedback</th>
        </tr></thead>
        <tbody>
          {form.nodes.map((node, i) => (
            <tr key={node.number} className={i === open ? "is-open" : undefined}>
              <td><button type="button" className="row-btn" aria-expanded={i === open} onClick={() => onOpen(i)}
                aria-label={`Node ${node.number}: open its form`}>{node.number}</button></td>
              <td className="wrap">{node.description || <span className="muted">none</span>}</td>
              <td>{node.test}</td>
              <td><code>{node.sans}</code></td>
              <td><code>{node.tans}</code></td>
              <td>{branchText(node.true)}</td>
              <td>{branchText(node.false)}</td>
              <td>{[node.true.feedback.trim() && "T", node.false.feedback.trim() && "F"].filter(Boolean).join(" ")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/* The node names a node can reach by following its branches (itself included): choosing one of
   them as its Next would close a loop, which STACK refuses on save. */
function reachableFrom(form: PrtForm, start: number): Set<number> {
  const byName = new Map(form.names.map((name, i) => [name, form.nodes[i]]));
  const seen = new Set([start]);
  const todo = [start];
  while (todo.length) {
    const node = byName.get(todo.pop()!);
    for (const next of [node?.true.next, node?.false.next]) {
      if (next !== null && next !== undefined && !seen.has(next)) { seen.add(next); todo.push(next); }
    }
  }
  return seen;
}

function NodeForm({ form, node, position, prtName, apply, questionPenalty, onDeleted }:
  { form: PrtForm; node: PrtNode; position: number; prtName: string; apply: (c: Parameters<ReturnType<typeof usePrtForm>["apply"]>[0]) => void;
    questionPenalty: string; onDeleted: () => void }) {
  const set = (attr: string, value: string | number | boolean | null) => apply({ kind: "node", index: position, attr, value });
  const name = form.names[position];
  const tests: [string, string][] = form.answer_tests;
  const nextOptions: [string, string, boolean?][] = [["stop", "stop"], ...form.names
    .filter((other) => other !== name)
    .map((other): [string, string, boolean?] => (reachableFrom(form, other).has(name)
      ? [String(other), `node ${other + 1} (would loop back here)`, true] : [String(other), `node ${other + 1}`])),
    // Adding a node and then pointing a branch at it were two steps, and the first closed the node the second is made in (a STACK expert, 2026-12-30).
    ["new", "a new node"]];
  const optionsNeed = node.testoptions_needed;
  return (
    <div className="node-form" role="group" aria-label={`Node ${node.number} of ${prtName}`}>
      <div className="spread">
        <h3 className="t-h3">Node {node.number}</h3>
        <Button kind="quiet" size="sm" icon="trash" disabled={form.nodes.length === 1}
          reason={form.nodes.length === 1 ? "A tree needs at least one node: delete the tree instead." : undefined}
          onClick={() => { apply({ kind: "delete_node", index: position }); onDeleted(); }}>{`Delete node ${node.number}`}</Button>
      </div>
      <div className="grid-form">
        <Field label={`Node ${node.number} description`} hint="Shown beside the node in the drawing: a few words saying what it checks." optional>
          {(id, d) => <CommitInput id={id} describedBy={d} value={node.description} onCommit={(v) => set("description", v)} />}
        </Field>
        <Field label="Answer test">{(id) => <Choice id={id} value={node.test} options={tests} onChange={(v) => set("test", v)} />}</Field>
        <Field label="SAns" hint="What is compared: usually the student's answer.">
          {(id, d) => <CommitInput id={id} describedBy={d} mono value={node.sans} onCommit={(v) => set("sans", v)} />}
        </Field>
        <Field label="TAns" hint="What it is compared with.">
          {(id, d) => <CommitInput id={id} describedBy={d} mono value={node.tans} onCommit={(v) => set("tans", v)} />}
        </Field>
        <Field label="Test options" optional={!optionsNeed}
          warn={optionsNeed && !node.testoptions.trim() ? `${node.test} needs ${optionsNeed}: Moodle won't save the question without it.` : undefined}
          hint={optionsNeed && node.testoptions.trim() ? `${node.test} needs ${optionsNeed}.` : undefined}>
          {(id, d) => <CommitInput id={id} describedBy={d} mono value={node.testoptions} onCommit={(v) => set("testoptions", v)} />}
        </Field>
        <Field label="Quiet">{(id) => <Choice id={id} value={node.quiet ? "1" : "0"} options={[["0", "No"], ["1", "Yes"]]}
          onChange={(v) => set("quiet", v === "1")} />}</Field>
      </div>
      <div className="branch-pair">
        {(["true", "false"] as const).map((which) => {
          const b = node[which];
          const word = which === "true" ? "true" : "false";
          const modes: [string, string][] = form.score_modes.map((m) => [m, m]);
          return (
            <div key={which} className={`branch branch--${which}`}>
              <p className="label">Node {node.number} when {word} <span className="muted small">({which === "true" ? "solid line, T" : "dashed line, F"})</span></p>
              <div className="grid-form">
                <Field label={`Mod, if ${word}`}>{(id) => <Choice id={id} value={b.scoremode} options={modes} onChange={(v) => set(`${which}scoremode`, v)} />}</Field>
                <Field label={`Score, if ${word}`}>{(id) => <CommitInput id={id} mono value={b.score} placeholder={b.default_score}
                  onCommit={(v) => set(`${which}score`, v)} />}</Field>
                <Field label={`Penalty, if ${word}`} hint={`Empty: the question's penalty, ${questionPenalty}.`}>
                  {(id, d) => <CommitInput id={id} describedBy={d} mono value={b.penalty} placeholder={questionPenalty}
                    onCommit={(v) => set(`${which}penalty`, v)} />}
                </Field>
                <Field label={`Next, if ${word}`}>{(id) => <Choice id={id} value={b.next === null ? "stop" : String(b.next)} options={nextOptions}
                  onChange={(v) => (v === "new" ? apply({ kind: "add_node", after: position, attr: `${which}next` })
                    : set(`${which}next`, v === "stop" ? null : Number(v)))} />}</Field>
              </div>
              <Field label="Answer note"
                hint={`STACK's label for where an answer ended up; question tests check it.${!b.answernote ? " Automatic: leave it, or clear it to go back to automatic." : ""}`}>
                {(id, d) => <CommitInput id={id} describedBy={d} mono value={b.answernote || b.automatic_note}
                  onCommit={(v) => set(`${which}answernote`, v)} />}
              </Field>
              <Field label={`Node ${node.number} ${word} feedback`} optional>
                {(id) => <CommitTextarea id={id} value={b.feedback} rows={2} onCommit={(v) => set(`${which}feedback`, v)} />}
              </Field>
            </div>
          );
        })}
      </div>
    </div>
  );
}
