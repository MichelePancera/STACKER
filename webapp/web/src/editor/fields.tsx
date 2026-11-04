/*
 * The editor's form pieces (mockup components.js: C.field, C.input, C.select, C.code).
 * A field's hint or warning is tied to its control (aria-describedby), so the reason is
 * read again whenever the control is reached. A warning is an icon and words, never
 * colour alone, and never a block.
 */
import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode, type TextareaHTMLAttributes } from "react";
import { Icon } from "../components/ui";
import { piecesOf, type Piece, type Syntax } from "./highlight";

export function Field({ label, hint, warn, optional, children, id }:
  { label: string; hint?: ReactNode; warn?: ReactNode; optional?: boolean; children: (id: string, describedBy?: string) => ReactNode; id?: string }) {
  const auto = useId();
  const controlId = id ?? `f${auto}`;
  const hintId = hint || warn ? `${controlId}-hint` : undefined;
  return (
    <div className="field">
      <label className="label" htmlFor={controlId}>{label}{optional ? <span className="muted small"> (optional)</span> : null}</label>
      {children(controlId, hintId)}
      {warn ? <p className="field-warn" id={hintId}><Icon name="alert" /><span>{warn}</span></p>
        : hint ? <p className="hint" id={hintId}>{hint}</p> : null}
    </div>
  );
}

/*
 * A form box's text, sent to the server's form after a short pause in typing, on leaving the
 * box, or on Enter: one change per pause, not per keystroke, so the edit counts (Save draft
 * wakes up, the preview follows) without waiting for the person to leave the box. It follows
 * its value when that changes from outside (an undo).
 */
const PAUSE_MS = 700;
function useCommitText(value: string, onCommit: (v: string) => void) {
  const [text, setText] = useState(value);
  const [shown, setShown] = useState(value);
  // The last text this box sent: the value coming back with it is its own echo, not a change
  // from outside, so the box keeps what the person typed since.
  const [sent, setSent] = useState(value);
  const timer = useRef<number | undefined>(undefined);
  if (shown !== value) {
    setShown(value);
    // Changed from outside (an undo): follow it. The server trims some fields ("Is it " comes back
    // as "Is it"), so an echo differing only in surrounding spaces is still an echo.
    if (value.trim() !== sent.trim()) { setText(value); setSent(value); }
  }
  useEffect(() => () => window.clearTimeout(timer.current), []);
  const commit = (v: string) => {
    window.clearTimeout(timer.current);
    if (v !== sent && v !== value) { setSent(v); onCommit(v); }
  };
  const type = (v: string) => {
    setText(v);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => commit(v), PAUSE_MS);
  };
  return { text, type, commit: () => commit(text), reset: () => { window.clearTimeout(timer.current); setText(value); } };
}

export function CommitInput({ id, value, onCommit, mono, placeholder, describedBy, disabled, label }:
  { id?: string; value: string; onCommit: (v: string) => void; mono?: boolean; placeholder?: string; describedBy?: string; disabled?: boolean; label?: string }) {
  const box = useCommitText(value, onCommit);
  return (
    <input id={id} className={mono ? "input input--mono" : "input"} type="text" value={box.text} placeholder={placeholder}
      aria-describedby={describedBy} aria-label={label} disabled={disabled} autoComplete="off" spellCheck={false}
      onChange={(e) => box.type(e.target.value)} onBlur={box.commit}
      onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); box.commit(); } if (e.key === "Escape") box.reset(); }} />
  );
}

/* The same for a longer text (a feedback, the feedback variables). */
export function CommitTextarea({ id, value, onCommit, describedBy, label, rows = 3, syntax = "text" }:
  { id?: string; value: string; onCommit: (v: string) => void; describedBy?: string; label?: string; rows?: number; syntax?: Syntax }) {
  const box = useCommitText(value, onCommit);
  return (
    <CodeArea id={id} syntax={syntax} value={box.text} rows={Math.max(rows, box.text.split("\n").length)}
      aria-describedby={describedBy} aria-label={label}
      onChange={(e) => box.type(e.target.value)} onBlur={box.commit} />
  );
}

/*
 * A code box with colours (editor/highlight.ts). The text box stays a plain textarea, so typing,
 * undo, selection and the screen reader work as in any box; its letters are transparent, and a
 * coloured copy of its text lies exactly under them, scrolled with it. The copy takes no clicks
 * and is hidden from screen readers.
 */
function CodeArea({ value, syntax, onScroll, ...rest }: TextareaHTMLAttributes<HTMLTextAreaElement> & { value: string; syntax: Syntax }) {
  const back = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const follow = () => {
    if (back.current && box.current) { back.current.scrollTop = box.current.scrollTop; back.current.scrollLeft = box.current.scrollLeft; }
  };
  // The box scrolls itself as text is typed or pasted: the copy follows after every change.
  useLayoutEffect(follow);
  return (
    <div className="code-area">
      <div ref={back} className="textarea textarea--code code-area__back" aria-hidden="true">
        {paint(piecesOf(value, syntax))}
        {/* A last empty line has no height in a div; one space gives it its height, as in the box. */}
        {value.endsWith("\n") ? " " : null}
      </div>
      <textarea ref={box} className="textarea textarea--code code-area__text" value={value} spellCheck={false}
        onScroll={(e) => { follow(); onScroll?.(e); }} {...rest} />
    </div>
  );
}

function paint(pieces: Piece[]): ReactNode[] {
  return pieces.map((p, i) => !p.kind ? p.text
    : <span key={i} className={`t-${p.kind}`}>{p.inner ? paint(p.inner) : p.text}</span>);
}

/* A choice: a value the list doesn't know is still shown as itself, never as the first choice. */
export function Choice({ id, value, options, onChange, describedBy, label }:
  { id?: string; value: string; options: [string, string, boolean?][]; onChange: (v: string) => void; describedBy?: string; label?: string }) {
  const all = options.some(([v]) => v === value) ? options : [...options, [value, `${value} (as written)`] as [string, string]];
  return (
    <select id={id} className="select" value={value} aria-describedby={describedBy} aria-label={label}
      onChange={(e) => onChange(e.target.value)}>
      {all.map(([v, l, off]) => <option key={v} value={v} disabled={off}>{l}</option>)}
    </select>
  );
}

/*
 * A section's text as one box (question text, variables, feedback): its text is the box's
 * value on every keystroke (the preview follows it), and one undo step is recorded when
 * the person leaves the box.
 */
export function CodeBox({ id, value, onType, onLeave, label, describedBy, minRows = 3, syntax = "text" }:
  { id?: string; value: string; onType: (v: string) => void; onLeave: (before: string) => void; label: string; describedBy?: string; minRows?: number; syntax?: Syntax }) {
  const entered = useRef(value);
  return (
    <CodeArea id={id} syntax={syntax} value={value} aria-label={label} aria-describedby={describedBy}
      rows={Math.min(24, Math.max(minRows, value.split("\n").length + 1))}
      onFocus={() => { entered.current = value; }}
      onChange={(e) => onType(e.target.value)}
      onBlur={() => onLeave(entered.current)} />
  );
}

/*
 * A box of plain prose (a plan's section): the body font, not the code font, and tall
 * enough for its text as it wraps, not only for its line breaks. Records a change on
 * leaving the box, as CodeBox does.
 */
export function ProseBox({ id, value, onType, onLeave, label, minRows = 3 }:
  { id?: string; value: string; onType: (v: string) => void; onLeave: (before: string) => void; label: string; minRows?: number }) {
  const entered = useRef(value);
  // About 90 characters to a line at the editor's width: a guess for the height, resizable by hand.
  const lines = value.split("\n").reduce((n, line) => n + Math.max(1, Math.ceil(line.length / 90)), 0);
  return (
    <textarea id={id} className="textarea" value={value} aria-label={label}
      rows={Math.min(24, Math.max(minRows, lines + 1))}
      onFocus={() => { entered.current = value; }}
      onChange={(e) => onType(e.target.value)}
      onBlur={() => onLeave(entered.current)} />
  );
}

/* A value the editor shows but can't change yet. */
export function ReadOnly({ label, value, plain }: { label: string; value: string | null | undefined; plain?: boolean }) {
  return (
    <div className="field">
      <span className="label">{label}</span>
      <div className={plain ? "ro-value ro-value--plain" : "ro-value"} aria-readonly="true">
        {value === null || value === undefined ? <span className="muted">Not set: STACK's default</span> : value || <span className="muted">Empty</span>}
      </div>
    </div>
  );
}
