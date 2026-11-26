/*
 * A list a check knows, in a step's side panel on the Assistants page (issue #66 part 3, 2026-11-26): what it
 * is, whether yours or ours is in use, its entries, and an editor in plain lines, one entry a line, in the shape
 * that list has (agents/check_lists.py). The server checks the shape before it keeps anything (422, in words);
 * Back to ours deletes your copy. An assistant can change the same list in the chat, when you ask
 * (agents/instructions_tool.py), with Undo there.
 */
import { useState } from "react";
import { api, ApiError, type CheckList } from "../api";
import { Badge, Button, Icon } from "../components/ui";

/* One box of the editor: what it holds, and how a line reads. */
type Box = { key: string; label: string; hint: string };
type Shape = {
  boxes: Box[];
  toText: (value: unknown) => Record<string, string>;   // the value as the boxes' lines
  fromText: (text: Record<string, string>) => unknown;  // the boxes' lines as the value; the server checks it
  count: (value: unknown) => number;
};

const lines = (text: string) => text.split("\n").map((l) => l.trim()).filter(Boolean);
/* "name: advice", "label | Maxima": split at the first separator only. */
const pairs = (text: string, separator: string) => lines(text).map((l) => {
  const at = l.indexOf(separator);
  return at < 0 ? [l, ""] : [l.slice(0, at).trim(), l.slice(at + separator.length).trim()];
});

const SHAPES: Record<string, Shape> = {
  form_only_tests: {
    boxes: [{ key: "tests", label: "Answer tests", hint: "One a line, as STACK names it: LowestTerms" }],
    toText: (v) => ({ tests: (v as string[]).join("\n") }),
    fromText: (t) => lines(t.tests),
    count: (v) => (v as string[]).length,
  },
  placeholder_words: {
    boxes: [{ key: "words", label: "Words, matched whole and in capitals as written", hint: "One a line: TODO" },
      { key: "phrases", label: "Phrases, matched anywhere and in any case", hint: "One a line: lorem ipsum" }],
    toText: (v) => { const w = v as { words: string[]; phrases: string[] }; return { words: w.words.join("\n"), phrases: w.phrases.join("\n") }; },
    fromText: (t) => ({ words: lines(t.words), phrases: lines(t.phrases) }),
    count: (v) => { const w = v as { words: string[]; phrases: string[] }; return w.words.length + w.phrases.length; },
  },
  forbidden_alternatives: {
    boxes: [{ key: "advice", label: "Function: what to use instead", hint: "One a line: printf: use string(x) or sconcat(...)" }],
    toText: (v) => ({ advice: Object.entries(v as Record<string, string>).map(([k, a]) => `${k}: ${a}`).join("\n") }),
    fromText: (t) => Object.fromEntries(pairs(t.advice, ":")),
    count: (v) => Object.keys(v as object).length,
  },
  answers_tried: {
    boxes: [{ key: "forms", label: "What the review calls it | the Maxima that makes it from the model answer {tans}",
      hint: "One a line: its model answer expanded | ev(expand({tans}), simp)" }],
    toText: (v) => ({ forms: (v as { label: string; maxima: string }[]).map((e) => `${e.label} | ${e.maxima}`).join("\n") }),
    fromText: (t) => pairs(t.forms, "|").map(([label, maxima]) => ({ label, maxima })),
    count: (v) => (v as unknown[]).length,
  },
};
/* A list this page doesn't know the shape of yet: its JSON, as it is. */
const AS_JSON: Shape = {
  boxes: [{ key: "json", label: "The list, as JSON", hint: "" }],
  toText: (v) => ({ json: JSON.stringify(v, null, 2) }),
  fromText: (t) => { try { return JSON.parse(t.json); } catch { return t.json; } },
  count: (v) => (Array.isArray(v) ? v.length : Object.keys(v as object).length),
};

export function CheckListBox({ list: start }: { list: CheckList }) {
  const [list, setList] = useState(start);
  const [editing, setEditing] = useState<Record<string, string> | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  const shape = SHAPES[list.name] ?? AS_JSON;
  const inUse = list.mine ?? list.ours;
  const done = (p: Promise<CheckList>) => {
    setBusy(true);
    setProblem("");
    p.then((next) => { setList(next); setEditing(null); setBusy(false); },
      (e: ApiError) => { setProblem(e.detail); setBusy(false); });
  };
  return (
    <div className="pipe-list stack-s">
      <div className="row-s">
        <b className="small">{list.title}</b>
        {list.mine ? <Badge tone="accent">Yours</Badge> : <Badge>Ours</Badge>}
        <span className="muted small">{shape.count(inUse)} entries</span>
      </div>
      <p className="muted small">{list.about}</p>
      {list.problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{list.problem}</span></p> : null}
      {editing ? (
        <div className="stack-s">
          {shape.boxes.map((box) => (
            <label key={box.key} className="field">
              <span className="small">{box.label}</span>
              <textarea className="textarea pipe-list__text" rows={Math.min(12, Math.max(4, (editing[box.key] ?? "").split("\n").length + 1))}
                value={editing[box.key] ?? ""} placeholder={box.hint} spellCheck={false}
                onChange={(e) => setEditing({ ...editing, [box.key]: e.target.value })} />
            </label>
          ))}
          <div className="row-s">
            <Button size="sm" kind="primary" loading={busy} loadingLabel="Saving…"
              onClick={() => done(api.saveCheckList(list.name, shape.fromText(editing)))}>Save as yours</Button>
            <Button size="sm" kind="quiet" onClick={() => { setEditing(null); setProblem(""); }}>Cancel</Button>
          </div>
          <p className="muted small">Yours is used on this computer only, from the next check; ours stays as it is.</p>
        </div>
      ) : (
        <details className="small">
          <summary>See the list</summary>
          <pre className="pipe-list__show">{Object.values(shape.toText(inUse)).join("\n\n")}</pre>
        </details>
      )}
      {problem ? <p className="field-error" role="alert"><Icon name="alert" /><span>{problem}</span></p> : null}
      {editing ? null : (
        <div className="row-s">
          <Button size="sm" kind="quiet" icon="edit" onClick={() => setEditing(shape.toText(inUse))}>Change it</Button>
          {list.mine ? <Button size="sm" kind="quiet" icon="undo" loading={busy} loadingLabel="Putting ours back…"
            onClick={() => done(api.resetCheckList(list.name))}>Back to ours</Button> : null}
        </div>
      )}
    </div>
  );
}
