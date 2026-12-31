/*
 * The INPUT and QTEST sections as forms (mockup screens/editor.js, inputSection and
 * testsSection): each line's KEY a fixed label in Moodle's words, only its value editable
 * (Michele, 2026-09-30). The rows, their labels, order and choices come from the server's
 * form (agents/keyed_form.py through /api/forms/keyed): this page parses nothing.
 */
import { useState } from "react";
import type { KeyedForm, KeyedRow } from "../api";
import { Button, Dialog, ErrorCard } from "../components/ui";
import { Choice, CodeBox, CommitInput, Field } from "./fields";
import { useKeyedForm, usePrtForm } from "./forms";
import { formWords } from "./words";

interface BoxProps {
  body: string;
  onChange: (body: string) => void;
  onType: (body: string) => void;
  onLeave: (before: string) => void;
}

/* The plain box, when the text doesn't read as a form: so it can be repaired. */
function Repair({ error, label, body, onType, onLeave }: { error: string; label: string } & Omit<BoxProps, "onChange">) {
  return (
    <div className="stack-s">
      <p className="field-warn">{formWords(error)} Here is its text, to repair it:</p>
      <CodeBox value={body} onType={onType} onLeave={onLeave} label={label} />
    </div>
  );
}

function RowControl({ row, set, describedBy, id }: { row: KeyedRow; set: (v: string) => void; describedBy?: string; id: string }) {
  if (row.choices.length) {
    return <Choice id={id} describedBy={describedBy} value={row.value} options={row.choices} onChange={set} />;
  }
  return <CommitInput id={id} describedBy={describedBy} mono value={row.value} placeholder={row.default ?? undefined} onCommit={set} />;
}

/* "Add a setting": the keys the section doesn't have yet, each with STACK's default as help. */
function AddRow({ form, apply, what }: { form: KeyedForm; apply: (key: string, value: string) => void; what: string }) {
  const [key, setKey] = useState("");
  const [value, setValue] = useState("");
  if (!form.addable.length) return null;
  const chosen = form.addable.find((a) => a.key === key);
  return (
    <div className="row-s">
      <select className="select input--sm" aria-label={`${what} to add`} value={key}
        onChange={(e) => { setKey(e.target.value); setValue(""); }}>
        <option value="">{`Add ${what}…`}</option>
        {form.addable.map((a) => <option key={a.key} value={a.key}>{a.label}</option>)}
      </select>
      {chosen ? (
        chosen.choices.length ? (
          <select className="select input--sm" aria-label={`${chosen.label}: its value`} value={value} onChange={(e) => setValue(e.target.value)}>
            <option value="">Choose…</option>
            {chosen.choices.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        ) : (
          <input className="input input--sm input--mono" aria-label={`${chosen.label}: its value`} value={value}
            placeholder={chosen.default ?? ""} onChange={(e) => setValue(e.target.value)} />
        )
      ) : null}
      <Button size="sm" icon="plus" disabled={!chosen || !value.trim()} onClick={() => { apply(key, value); setKey(""); setValue(""); }}>Add</Button>
    </div>
  );
}

export function InputSection({ name, body, onChange, onType, onLeave }: { name: string } & BoxProps) {
  const { form, error, changeError, apply } = useKeyedForm("INPUT", body, onChange);
  if (error) return <Repair error={error} label={`Input ${name}, as text`} body={body} onType={onType} onLeave={onLeave} />;
  if (!form) return <p className="muted small" role="status"><span className="spinner" aria-hidden="true" /> Reading the input…</p>;
  return (
    <div className="stack">
      {changeError ? <ErrorCard title="That change wasn't made." safe={formWords(changeError)} /> : null}
      <div className="grid-form">
        {form.rows.filter((r) => !r.hidden).map((row) => (
          <Field key={row.key} label={row.label}
            hint={row.required && !row.value ? "Required." : row.key === "TANS" ? "A variable from the question variables, or an expression." : undefined}>
            {(id, d) => <RowControl id={id} describedBy={d} row={row}
              set={(v) => apply({ kind: "set", position: row.position, value: v })} />}
          </Field>
        ))}
      </div>
      <AddRow form={form} what="a setting" apply={(key, value) => apply({ kind: "add", key, value })} />
    </div>
  );
}

// --- Question tests: all in one section, folded together (standing rule) ------------------

interface TestBox { label: string; body: string }

export function QuestionTests({ tests, prts, inputNames, onChange, onType, onLeave, onAdd }: {
  tests: TestBox[];
  prts: { name: string; body: string }[];
  inputNames: string[];
  onChange: (label: string, body: string) => void;
  onType: (label: string, body: string) => void;
  onLeave: (label: string, before: string) => void;
  onAdd: () => string;
}) {
  const [open, setOpen] = useState<string | null>(null);
  const live = tests.filter((t) => t.body.trim());
  return (
    <div className="stack">
      <p className="hint">Answers STACK tries at every check, with where each tree should end. Click a test's number to change or delete it.</p>
      {live.length ? (
        <div className="table-wrap">
          <table className="dtable dtable--tests">
            <caption className="sr-only">Question tests</caption>
            <thead><tr><th scope="col">#</th><th scope="col">Description</th><th scope="col">Typed</th><th scope="col">Expected</th></tr></thead>
            <tbody>
              {live.map((t) => (
                <TestRow key={t.label} test={t} prts={prts} inputNames={inputNames} open={open === t.label}
                  onOpen={() => setOpen(open === t.label ? null : t.label)}
                  onChange={(b) => onChange(t.label, b)} onType={(b) => onType(t.label, b)} onLeave={(b) => onLeave(t.label, b)} />
              ))}
            </tbody>
          </table>
        </div>
      ) : <p className="muted small">No question tests yet.</p>}
      <div className="row-s">
        <Button kind="quiet" size="sm" icon="plus" onClick={() => setOpen(onAdd())}>Add a question test</Button>
      </div>
    </div>
  );
}

const testNumber = (label: string) => label.replace(/^QTEST\s*/, "");

function TestRow({ test, prts, inputNames, open, onOpen, onChange, onType, onLeave }: {
  test: TestBox; prts: { name: string; body: string }[]; inputNames: string[]; open: boolean; onOpen: () => void;
  onChange: (b: string) => void; onType: (b: string) => void; onLeave: (b: string) => void;
}) {
  const prtNames = prts.map((p) => p.name);
  const { form, error, changeError, apply } = useKeyedForm("QTEST", test.body, onChange, inputNames, prtNames);
  const [confirm, setConfirm] = useState(false);
  const number = testNumber(test.label);
  const rows = form?.rows ?? [];
  const description = rows.find((r) => r.key === "DESCRIPTION")?.value ?? "";
  const typed = rows.filter((r) => r.key.startsWith("INPUT "));
  const expects = rows.filter((r) => r.key.startsWith("EXPECT "));
  return (
    <>
      <tr className={open ? "is-open" : undefined}>
        <td><button type="button" className="row-btn" aria-expanded={open} onClick={onOpen}
          aria-label={`Test ${number}: open it to change or delete it`}>{number}</button></td>
        <td className="wrap">{error ? <span className="field-warn">Can't be read as a form</span> : description}</td>
        <td className="wrap">{typed.map((r) => <div key={r.key}><code>{r.key.slice(6)} = {r.value}</code></div>)}</td>
        <td className="wrap">{expects.map((r) => <div key={r.key}>{r.key.slice(7)}: {expectWords(r.value)}</div>)}</td>
      </tr>
      {open ? (
        <tr className="test-form-row"><td colSpan={4}>
          <div className="test-form" role="group" aria-label={`Question test ${number}`}>
            <div className="spread">
              <h3 className="t-h3">Test {number}</h3>
              <Button kind="quiet" size="sm" icon="trash" onClick={() => setConfirm(true)}>Delete this test…</Button>
            </div>
            {changeError ? <ErrorCard title="That change wasn't made." safe={formWords(changeError)} /> : null}
            {error ? <Repair error={error} label={`Question test ${number}, as text`} body={test.body} onType={onType} onLeave={onLeave} />
              : form ? (
                <>
                  <div className="grid-form">
                    {rows.map((row) => (
                      <Field key={row.key} label={row.key === "DESCRIPTION" ? `Test ${number} description` : row.label} optional={row.key === "DESCRIPTION"}
                        hint={row.key.startsWith("INPUT ") ? "Typed as a student would, or a question variable." : undefined}>
                        {(id, d) => row.key.startsWith("EXPECT ")
                          ? <ExpectControl id={id} row={row} prt={prts.find((p) => p.name === row.key.slice(7))}
                            set={(v) => apply({ kind: "set", position: row.position, value: v })} />
                          : <CommitInput id={id} describedBy={d} mono={row.key !== "DESCRIPTION"} value={row.value}
                            onCommit={(v) => apply({ kind: "set", position: row.position, value: v })} />}
                      </Field>
                    ))}
                  </div>
                  <AddRow form={form} what="a line" apply={(key, value) => apply({ kind: "add", key, value })} />
                </>
              ) : <p className="muted small" role="status"><span className="spinner" aria-hidden="true" /> Reading the test…</p>}
          </div>
          {confirm ? (
            <Dialog title={`Delete test ${number}?`} onClose={() => setConfirm(false)}
              foot={<><Button onClick={() => setConfirm(false)}>Keep it</Button>
                <Button kind="danger" onClick={() => { setConfirm(false); onChange(""); }}>Delete the test</Button></>}>
              <p>It stops being run at each check; the question itself doesn't change. Undo brings it back until you save.</p>
            </Dialog>
          ) : null}
        </td></tr>
      ) : null}
    </>
  );
}

/* The two outcomes that are not a branch of the tree (agents/prt_qtest_format.py, _parse_expect_value). */
const WHOLE_TREE_OUTCOMES: [string, string][] = [
  ["NULL", "the input rejects the answer (no tree runs)"],
  ["BAIL", "the tree stops on an error"],
];

/* "NODE0-T" -> "node 1, true", "NULL" -> its words; "NOTE=[ prt1-1-F | prt1-2-T ]", a note kept as its file has it; anything else as written. */
function expectWords(value: string): string {
  const m = /^NODE(\d+)-([TF])$/.exec(value.trim());
  const whole = WHOLE_TREE_OUTCOMES.find(([v]) => v === value.trim());
  const note = /^NOTE=(.*?)(?: SCORE=| PENALTY=|$)/.exec(value.trim());
  if (note) return note[1] ? `the answer note ${note[1]}` : "no answer note";
  return m ? `ends at node ${Number(m[1]) + 1}, ${m[2] === "T" ? "true" : "false"}` : whole ? whole[1] : value;
}

/* Where a tree should end: a choice of its nodes' branches, from the tree's own form; written by hand otherwise. */
function ExpectControl({ id, row, prt, set }: { id: string; row: KeyedRow; prt?: { name: string; body: string }; set: (v: string) => void }) {
  const { form } = usePrtForm(prt?.name ?? "", prt?.body ?? "", () => undefined);
  const simple = /^(NODE\d+-[TF]|NULL|BAIL)?$/.test(row.value.trim());
  if (!prt || !form || !simple) {
    return <CommitInput id={id} mono value={row.value} onCommit={set} />;
  }
  const ends: [string, string][] = form.names.flatMap((name): [string, string][] => [
    [`NODE${name}-T`, `node ${name + 1}, true`], [`NODE${name}-F`, `node ${name + 1}, false`]]);
  return <Choice id={id} value={row.value.trim()} options={[...ends, ...WHOLE_TREE_OUTCOMES]} onChange={set} />;
}
