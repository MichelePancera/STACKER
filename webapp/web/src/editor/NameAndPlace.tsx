/*
 * A new question's name and its category, at the foot of the form (pages/EditorPage.tsx): both have a sensible start, the
 * first words of the text and the category used last, so nobody has to answer them before writing.
 */
import { useEffect, useMemo, useState } from "react";
import type { QuestionItem } from "../api";

/* A name from the question's text: "Solve {a}x + {b} = {c}." is "Solve ax + b = c". "" when it has no words. */
export function nameFrom(text: string): string {
  const line = text.replace(/<[^>]+>/g, " ").replace(/\[\[[^\]]*\]\]/g, " ").split("\n").map((l) => l.trim()).find(Boolean) ?? "";
  const plain = line.replace(/\\[a-zA-Z]+/g, " ").replace(/[{}$\\]/g, "").replace(/\s+/g, " ").replace(/[\s.,:;?!]+$/, "").trim();
  if (!/[A-Za-zÀ-ÿ]{2}/.test(plain)) return "";
  return plain.length <= 50 ? plain : plain.slice(0, 50).replace(/\s+\S*$/, "");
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
