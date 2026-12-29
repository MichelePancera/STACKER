/*
 * The short form of "Write it myself" (agents/short_form.py; 2026-12-29): the text, its right answer, the numbers that
 * change and the usual mistakes. Code writes the rest of the question as the person types, with no AI: the page
 * (pages/EditorPage.tsx) puts it in its sections, so the preview, Check with STACK, Save draft and Add to bank are the
 * ones it always had, and "All the fields" shows what was made.
 *
 * WHY. A blind tester with a question in mind met Maxima, ta1, PRT, AlgEquiv and the answer written twice, and asked for
 * "a simple form of question text and correct answer".
 */
import { useEffect, useRef, useState } from "react";
import { api, ApiError, type Section, type ShortBox, type ShortFormData, type ShortProblem } from "../api";
import { Button, Icon } from "../components/ui";

const OTHERWISE = "That isn't right. Check each step and try again.";
const NEARLY = "The value is right, but it isn't written as asked.";
const newBox = (): ShortBox => ({ kind: "expression", answer: "", check: "value", otherwise: OTHERWISE, nearly: NEARLY, mistakes: [], options: [] });
export const EMPTY_FORM: ShortFormData = { text: "", values: {}, only_if: "", boxes: [newBox()], solution: "" };
/* Whether the person wrote anything worth asking about before leaving. */
export const hasWords = (f: ShortFormData) => !!(f.text.trim() || f.solution.trim() || f.boxes.some((b) => b.answer.trim() || b.options.some((o) => o.text.trim())));

/* How an answer is checked, in a teacher's words; the server's names (agents/question_form.py's CHECKS). `number`: it needs one. */
const CHECKS: { id: string; label: string; number?: string; near?: boolean }[] = [
  { id: "value", label: "Right in any form" },
  { id: "expanded", label: "Must be expanded", near: true },
  { id: "factored", label: "Must be factorised", near: true },
  { id: "lowest terms", label: "Must be a fraction in lowest terms", near: true },
  { id: "close", label: "Right if close enough (relative error)", number: "0.01" },
  { id: "decimals", label: "Must have this many decimal places", number: "2", near: true },
  { id: "figures", label: "Must have this many significant figures", number: "3", near: true },
];

/* What the form gives the page: the question's sections when it reads, or why not yet. */
export interface ShortFormState { sections: Section[] | null; waits: string }

/* A range said beside its box: "2..9" alone was taken for a hint, not a value (a tester, 2026-12-29). */
function rangeWords(values: string) {
  const range = values.match(/^\s*(-?\d+)\s*\.\.\s*(-?\d+)\s*(?:not\s+(.+?))?\s*$/);
  return range ? <span className="small muted short-form__range">from {range[1]} to {range[2]}{range[3] ? `, not ${range[3]}` : ""}</span> : null;
}

export function ShortForm({ value, onChange, onMade, onTextLeft }: {
  value: ShortFormData; onChange: (f: ShortFormData) => void; onMade: (s: ShortFormState) => void; onTextLeft?: (text: string) => void;
}) {
  const [names, setNames] = useState<string[]>([]);
  const [problems, setProblems] = useState<ShortProblem[]>([]);
  const [notes, setNotes] = useState<string[]>([]);
  const [variants, setVariants] = useState(0);
  const [failure, setFailure] = useState("");
  const [round, setRound] = useState(0);
  const text = useRef<HTMLTextAreaElement>(null);
  const made = useRef(onMade);
  made.current = onMade;
  const key = JSON.stringify(value);
  // Nothing is asked for a form nobody has touched; a problem shows once the person has stopped typing.
  useEffect(() => {
    if (!hasWords(value)) { setProblems([]); setNotes([]); setNames([]); setVariants(0); made.current({ sections: null, waits: "Write the question first" }); return; }
    let live = true;
    made.current({ sections: null, waits: "Making the question…" });
    const timer = window.setTimeout(() => {
      api.shortForm(value).then((r) => {
        if (!live) return;
        setFailure("");
        setNames(r.names);
        setProblems(r.problems ?? []);
        setNotes(r.notes ?? []);
        setVariants(r.variants ?? 0);
        made.current(r.sections
          ? { sections: [...r.sections, { label: "DEPLOYED", body: (r.seeds ?? []).join(" ") }], waits: "" }
          : { sections: null, waits: "Finish the form first" });
      }, (e: ApiError) => { if (live) { setFailure(e.detail); made.current({ sections: null, waits: "Finish the form first" }); } });
    }, 600);
    return () => { live = false; window.clearTimeout(timer); };
    // `key` stands for the form.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, round]);

  const set = (change: Partial<ShortFormData>) => onChange({ ...value, ...change });
  const setBox = (at: number, change: Partial<ShortBox>) => set({ boxes: value.boxes.map((b, i) => (i === at ? { ...b, ...change } : b)) });
  const why = (where: ShortProblem["where"], box = 0, number = 0) => problems.filter((p) => p.where === where && (!box || p.box === box) && (!number || p.number === number || !p.number));
  const changing = [...new Set([...names, ...Object.keys(value.values)])];
  /* A number that changes, put where the cursor is, named by the first free letter. */
  const addNumber = () => {
    const free = [..."abcdkmnpqrs"].find((c) => !changing.includes(c)) ?? `n${changing.length}`;
    const at = text.current?.selectionStart ?? value.text.length;
    set({ text: `${value.text.slice(0, at)}{${free}}${value.text.slice(at)}`, values: { ...value.values, [free]: "2..9" } });
    window.setTimeout(() => { text.current?.focus(); text.current?.setSelectionRange(at + free.length + 2, at + free.length + 2); }, 0);
  };
  const several = value.boxes.length > 1;

  return (
    <div className="stack-l short-form" aria-label="The short form">
      <section className="card stack-s">
        <label className="label" htmlFor="sf-text">What the student reads</label>
        <textarea id="sf-text" ref={text} className="textarea" rows={3} autoFocus value={value.text} placeholder={"Solve {a}x + {b} = {c}."}
          onChange={(e) => set({ text: e.target.value })} onBlur={() => onTextLeft?.(value.text)} aria-describedby="sf-text-hint" />
        <div className="row-s">
          {/* Once there is one, the hint is enough: two testers who had typed {n} pressed it to define n, and got a stray {a}. */}
          {changing.length ? null : <Button size="sm" icon="plus" onClick={addNumber}>Insert a number that changes</Button>}
          <span className="hint" id="sf-text-hint">{changing.length ? "Another number that changes:" : "To give each student other numbers, write"} <code>{changing.includes("a") ? "{b}" : "{a}"}</code>{changing.length ? "" : " in place of one"}. Maths is found by itself; <code>$…$</code> says where it is.</span>
        </div>
        <Why problems={why("text")} />
        {changing.length ? (
          <fieldset className="pipe-set stack-s"><legend>The numbers that change, and what each can be</legend>
            <div className="short-form__numbers">
              {changing.map((n) => (
                <label key={n} className="row-s"><code>{n}</code>
                  <input className="input" aria-label={`Values of ${n}`} value={value.values[n] ?? "2..9"} placeholder="2..9"
                    onChange={(e) => set({ values: { ...value.values, [n]: e.target.value } })} />
                  {rangeWords(value.values[n] ?? "2..9")}
                  {names.includes(n) ? null : (
                    <Button size="sm" kind="quiet" icon="trash" onClick={() => set({ values: Object.fromEntries(Object.entries(value.values).filter(([k]) => k !== n)) })}>Remove {n}</Button>
                  )}
                </label>
              ))}
            </div>
            <p className="hint">A range (<code>-5..5 not 0</code>), a list (<code>2, 3, 5</code>), or worked out from the others (<code>a*b</code>).</p>
            <Why problems={why("numbers")} />
            <details><summary className="small">Leave some out</summary>
              <label className="label" htmlFor="sf-only">Only numbers for which</label>
              <input id="sf-only" className="input" value={value.only_if} placeholder="b > a" onChange={(e) => set({ only_if: e.target.value })} />
            </details>
            <Why problems={why("only_if")} />
          </fieldset>
        ) : null}
      </section>

      {value.boxes.map((b, i) => (
        <AnswerBox key={i} at={i} box={b} several={several} why={why} set={(change) => setBox(i, change)}
          remove={several ? () => set({ boxes: value.boxes.filter((_, j) => j !== i), text: value.text.replace(new RegExp(`\\s*\\[\\[ans${i + 1}\\]\\]`, "g"), "")
            .replace(/\[\[ans(\d+)\]\]/g, (_, n) => `[[ans${Number(n) > i + 1 ? Number(n) - 1 : n}]]`) }) : undefined} />
      ))}
      {value.boxes.length < 6 ? (
        <div><Button size="sm" kind="quiet" icon="plus" onClick={() => set({ boxes: [...value.boxes, newBox()],
          // With more than one, each has its place in the text, there to be moved.
          text: [...value.boxes, 0].reduce<string>((t, _, n) => (t.includes(`[[ans${n + 1}]]`) ? t : `${t.trimEnd()}\n[[ans${n + 1}]]`), value.text) })}>Another answer</Button></div>
      ) : null}

      <section className="card stack-s">
        <label className="label" htmlFor="sf-solution">Worked solution <span className="muted">(optional)</span></label>
        <textarea id="sf-solution" className="textarea" rows={3} value={value.solution} placeholder={"Take {b} from both sides, then divide by {a}."}
          onChange={(e) => set({ solution: e.target.value })} />
        <Why problems={why("solution")} />
      </section>

      <div role="status" className="stack-s">
        {failure ? <p className="field-error"><Icon name="alert" /><span>{failure} </span><Button size="sm" onClick={() => setRound((r) => r + 1)}>Try again</Button></p> : null}
        <Why problems={[...why("stack"), ...why("form")]} />
        {notes.map((n) => <p key={n} className="small muted">{n}</p>)}
        {variants > 1 ? <p className="small muted">{variants} versions, each worked out by STACK: students get different ones.</p> : null}
      </div>
    </div>
  );
}

function Why({ problems }: { problems: ShortProblem[] }) {
  return <>{problems.map((p) => <p key={p.says} className="field-error"><Icon name="alert" /><span>{p.says}</span></p>)}</>;
}

function AnswerBox({ at, box, several, why, set, remove }: {
  at: number; box: ShortBox; several: boolean; why: (where: ShortProblem["where"], box?: number, number?: number) => ShortProblem[];
  set: (change: Partial<ShortBox>) => void; remove?: () => void;
}) {
  const n = at + 1;
  const name = several ? `Answer ${n}` : "The right answer";
  const [word, detail] = [CHECKS.find((c) => box.check.startsWith(c.id)) ?? CHECKS[0]!, box.check.match(/[\d.]+$/)?.[0] ?? ""];
  const mistake = (i: number, change: Partial<ShortBox["mistakes"][number]>) => set({ mistakes: box.mistakes.map((m, j) => (j === i ? { ...m, ...change } : m)) });
  const option = (i: number, change: Partial<ShortBox["options"][number]>) => set({ options: box.options.map((o, j) => (j === i ? { ...o, ...change } : o)) });
  return (
    <section className="card stack-s" aria-label={name}>
      <div className="spread">
        <h2 className="label">{name}{several ? <span className="muted"> (goes where the text says <code>{`[[ans${n}]]`}</code>)</span> : null}</h2>
        <div className="modes__row" role="radiogroup" aria-label={`${name}: how it is given`}>
          {(["expression", "choice"] as const).map((kind) => (
            <button key={kind} type="button" className="mode" role="radio" aria-checked={box.kind === kind}
              onClick={() => set({ kind, options: kind === "choice" && !box.options.length ? [{ text: "", right: true, says: "" }, { text: "", right: false, says: "" }, { text: "", right: false, says: "" }] : box.options })}>
              {kind === "expression" ? "They type it" : "They choose it"}</button>
          ))}
          {remove ? <Button size="sm" kind="quiet" icon="trash" onClick={remove}>Remove</Button> : null}
        </div>
      </div>
      {box.kind === "expression" ? <>
        <div className="grid-form">
          <input className="input" aria-label={name} value={box.answer} placeholder="({c}-{b})/{a}" onChange={(e) => set({ answer: e.target.value })} />
          <select className="select" aria-label={`${name}: how it is checked`} value={word.id}
            onChange={(e) => { const c = CHECKS.find((x) => x.id === e.target.value)!; set({ check: c.number ? `${c.id} ${c.number}` : c.id }); }}>
            {CHECKS.map((c) => <option key={c.id} value={c.id}>{c.label}</option>)}
          </select>
          {word.number ? <input className="input" aria-label={word.label} value={detail} onChange={(e) => set({ check: `${word.id} ${e.target.value}` })} /> : null}
        </div>
        <Why problems={[...why("answer", n), ...why("check", n)]} />
        {box.mistakes.map((m, i) => (
          <div key={i} className="short-form__pair">
            <input className="input" aria-label={`Usual mistake ${i + 1}: what they answer`} value={m.answer} placeholder="({c}+{b})/{a}" onChange={(e) => mistake(i, { answer: e.target.value })} />
            <input className="input" aria-label={`Usual mistake ${i + 1}: what you tell them`} value={m.says} placeholder="You added {b}: take it from both sides." onChange={(e) => mistake(i, { says: e.target.value })} />
            <Button size="sm" kind="quiet" icon="trash" onClick={() => set({ mistakes: box.mistakes.filter((_, j) => j !== i) })}>Remove</Button>
            <Why problems={why("mistake", n, i + 1)} />
          </div>
        ))}
        <div><Button size="sm" icon="plus" onClick={() => set({ mistakes: [...box.mistakes, { answer: "", says: "" }] })}>A usual mistake</Button></div>
      </> : <>
        <p className="hint">Tick the right one. Tick more than one and students tick more than one too. Their order changes by itself.</p>
        {box.options.map((o, i) => (
          <div key={i} className="short-form__option">
            <input type="checkbox" aria-label={`Option ${i + 1} is right`} checked={o.right} onChange={(e) => option(i, { right: e.target.checked })} />
            <input className="input" aria-label={`Option ${i + 1}`} value={o.text} placeholder={`Option ${i + 1}`} onChange={(e) => option(i, { text: e.target.value })} />
            <input className="input" aria-label={`Option ${i + 1}: what you tell them`} value={o.says} placeholder={o.right ? "What you tell them (optional)" : "Why it isn't (optional)"} onChange={(e) => option(i, { says: e.target.value })} />
            <Button size="sm" kind="quiet" icon="trash" onClick={() => set({ options: box.options.filter((_, j) => j !== i) })}>Remove</Button>
          </div>
        ))}
        <Why problems={[...why("option", n), ...why("answer", n)]} />
        <div><Button size="sm" icon="plus" onClick={() => set({ options: [...box.options, { text: "", right: false, says: "" }] })}>An option</Button></div>
      </>}
      <div className="field">
        <label className="label small" htmlFor={`sf-other-${n}`}>What any other wrong answer is told</label>
        <input id={`sf-other-${n}`} className="input" value={box.otherwise} onChange={(e) => set({ otherwise: e.target.value })} />
      </div>
      {box.kind === "expression" && word.near ? (
        <div className="field">
          <label className="label small" htmlFor={`sf-near-${n}`}>Right value, wrong form: half the marks, and</label>
          <input id={`sf-near-${n}`} className="input" value={box.nearly} onChange={(e) => set({ nearly: e.target.value })} />
        </div>
      ) : null}
    </section>
  );
}
