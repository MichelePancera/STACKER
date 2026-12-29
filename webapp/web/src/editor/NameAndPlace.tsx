/*
 * A new question's name and its category, at the foot of a blank form and the head of a copy (pages/EditorPage.tsx): both have a sensible start, the
 * first words of the text and the category used last, so nobody has to answer them before writing.
 */
import { useEffect, useMemo, useState } from "react";
import type { QuestionItem } from "../api";

const SIGNS: Record<string, string> = { times: "×", cdot: "·", div: "÷", pm: "±", pi: "π", le: "≤", leq: "≤", ge: "≥", geq: "≥", ne: "≠", neq: "≠", int: "∫", sum: "∑",
  infty: "∞", alpha: "α", beta: "β", theta: "θ", lambda: "λ" };
const WORDS = new Set(["sin", "cos", "tan", "ln", "log", "exp", "lim", "det"]);
const grouped = (part: string) => /^[\w.√π]*$/.test(part.trim()) ? part.trim() : `(${part.trim()})`;

/* LaTeX as one would type it in a name: \frac{6}{\sqrt{12}} is 6/√12 (a tester's "Simplify 6 12", 2026-12-29). */
function plainMaths(text: string): string {
  let now = text.replace(/(^|[^\w}\]^])\{(\w+)\}/g, "$1$2"), before = "";
  while (now !== before) {
    before = now;
    now = now.replace(/\\sqrt\s*\{([^{}]*)\}/g, (_, inside) => `√${grouped(inside)}`)
      .replace(/\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}/g, (_, top, under) => `${grouped(top)}/${grouped(under)}`);
  }
  return now.replace(/\\([a-zA-Z]+)/g, (_, command) => SIGNS[command] ?? (WORDS.has(command) ? `${command} ` : " ")).replace(/\\[()[\]]/g, "");
}

/* A name from the question's text: "Solve {a}x + {b} = {c}." is "Solve ax + b = c". "" when it has no words. */
export function nameFrom(text: string): string {
  const line = text.replace(/<[^>]+>/g, " ").replace(/\[\[[^\]]*\]\]/g, " ").split("\n").map((l) => l.trim()).find(Boolean) ?? "";
  const plain = plainMaths(line).replace(/[{}$\\]/g, "").replace(/\s*([×÷])\s*/g, " $1 ").replace(/ \(/g, (m, at: number, all: string) => /(sin|cos|tan|ln|log|exp|det)$/.test(all.slice(0, at)) ? "(" : m).replace(/\s+/g, " ").replace(/[\s.,:;?!]+$/, "").trim();
  if (!/[A-Za-zÀ-ÿ]{2}/.test(plain)) return "";
  return plain.length <= 50 ? plain : plain.slice(0, 50).replace(/\s+\S*$/, "").replace(/(\s+(a|an|and|at|by|for|from|in|is|of|on|or|the|to|with))+$/i, "");
}

export function NameAndPlace({ name, category, questions, onName, onCategory }: {
  name: string; category: string; questions: QuestionItem[]; onName: (name: string) => void; onCategory: (category: string) => void;
}) {
  const [typed, setTyped] = useState(name);
  useEffect(() => setTyped(name), [name]);
  const categories = useMemo(() => [...new Set([category, ...questions.map((q) => q.category)].filter(Boolean))].sort(), [questions, category]);
  return (
    <section className="card short-form__where" aria-label="Its name and its place">
      <div className="stack-s">
        <label className="label" htmlFor="new-name">Question name</label>
        <input id="new-name" className="input" value={typed} placeholder="From its text, if you leave it empty" onChange={(e) => setTyped(e.target.value)}
          onBlur={() => { if (typed.trim() !== name) onName(typed.trim()); }} onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} />
      </div>
      <div className="stack-s">
        <label className="label" htmlFor="new-cat">Where it goes in your bank</label>
        <select id="new-cat" className="select" value={category} onChange={(e) => onCategory(e.target.value)}>
          <option value="">The top of the bank (no category)</option>
          {categories.map((c) => <option key={c} value={c}>{c}</option>)}
        </select>
      </div>
    </section>
  );
}
