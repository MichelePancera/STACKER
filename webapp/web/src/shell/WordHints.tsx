/*
 * A word explained where it stands (Michele, 2026-10-31): the pointer resting on a word of the app
 * or of STACK for a moment, without clicking, shows one short line about it. The blind testers'
 * unknown words (Planner, Question variables, AlgEquiv...) are the list.
 *
 * Which words: those in hints.json, and each assistant's name, with the role line its agent.json
 * gives (the Instructions page shows the same). A word is explained where it stands alone, as a
 * button, a label, a heading, a tab or a road step: the text of the element under the pointer, or
 * of one of its few closest parents, is the word itself. Words inside a sentence are not.
 *
 * Mounted once, in the shell: no page marks its words. A click, a key or a scroll hides the line.
 */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { api } from "../api";
import words from "./hints.json";

const WAIT_MS = 700;
const LOOK_UP = 4;   // how many parents are tried: a word's own <b> or <span>, its button, its label
const LONGEST = 40;  // longer text is a sentence, not a word

const HINTS = new Map(Object.entries(words).filter(([word]) => !word.startsWith("_"))
  .map(([word, hint]) => [word.toLowerCase(), hint]));

/* The assistants' names and roles, read once; until then (or if the read fails) only hints.json. */
let assistants: Map<string, string> | null = null;
function readAssistants() {
  if (assistants) return;
  assistants = new Map();
  api.agents().then((r) => {
    for (const a of r.agents) if (a.role) assistants!.set(a.name.toLowerCase(), `${a.name}: ${a.role}.`);
  }, () => undefined);
}

function hintFor(text: string): string | undefined {
  const word = text.trim().replace(/\s+/g, " ").toLowerCase();
  return HINTS.get(word) ?? assistants?.get(word);
}

/* The element under the pointer, or a close parent, whose whole text is a word with a hint. */
function wordAt(target: EventTarget | null): { at: Element; hint: string } | null {
  let el = target instanceof Element ? target : null;
  for (let i = 0; el && i < LOOK_UP; i++, el = el.parentElement) {
    if (el.closest("textarea, input, select, [contenteditable=true], .word-hint")) return null;
    const text = el.textContent ?? "";
    if (text.length > LONGEST) return null;
    const hint = hintFor(text);
    if (hint) return { at: el, hint };
  }
  return null;
}

/*
 * STACK's words inside a sentence of an assistant (team runs 2-3: PRT, AlgEquiv, qtest, follow-through,
 * glider...): each is wrapped on its own, dotted, so the pointer resting on it shows its line as above.
 * Only these words, never the app's everyday ones (Plan, Build, Review) that a sentence uses plainly.
 */
const IN_SENTENCES = ["AlgEquiv", "FacForm", "EqualComAss", "CasEqual", "NumAbsolute", "NumRelative", "SAns", "TAns",
  "PRT", "Potential response tree", "Question variables", "Feedback variables", "Question note", "Answer note",
  "Question tests", "qtest_verdicts", "qtest", "dead branch", "dead node", "dummy node", "node", "forbidwords",
  "Forbidden words", "follow-through", "glider", "simp:false", "Auto-simplify", "reference sheet"];
const TERMS = new RegExp(`(?<![\\w:])(${IN_SENTENCES.slice().sort((a, b) => b.length - a.length)
  .map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})(?![\\w])`, "gi");

export function markTerms(text: string, key: string | number): ReactNode[] {
  const out: ReactNode[] = [];
  let last = 0;
  let m: RegExpExecArray | null;
  TERMS.lastIndex = 0;
  while ((m = TERMS.exec(text))) {
    if (!hintFor(m[0])) continue;
    if (m.index > last) out.push(text.slice(last, m.index));
    out.push(<span className="term" key={`${key}-${m.index}`}>{m[0]}</span>);
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

export function WordHints() {
  const [shown, setShown] = useState<{ hint: string; left: number; top: number } | null>(null);
  const under = useRef<Element | null>(null);
  useEffect(() => {
    readAssistants();
    let timer = 0;
    const hide = () => { window.clearTimeout(timer); under.current = null; setShown(null); };
    const over = (e: MouseEvent) => {
      const found = wordAt(e.target);
      if (found?.at === under.current) return;
      hide();
      if (!found) return;
      under.current = found.at;
      timer = window.setTimeout(() => {
        const box = found.at.getBoundingClientRect();
        // Below the word, kept inside the window (the line is at most 320 px wide).
        setShown({ hint: found.hint, left: Math.max(8, Math.min(box.left, window.innerWidth - 328)), top: box.bottom + 6 });
      }, WAIT_MS);
    };
    document.addEventListener("mouseover", over);
    document.addEventListener("mousedown", hide, true);
    document.addEventListener("keydown", hide, true);
    window.addEventListener("scroll", hide, true);
    return () => {
      hide();
      document.removeEventListener("mouseover", over);
      document.removeEventListener("mousedown", hide, true);
      document.removeEventListener("keydown", hide, true);
      window.removeEventListener("scroll", hide, true);
    };
  }, []);
  return shown ? <div className="word-hint" role="tooltip" style={{ left: shown.left, top: shown.top }}>{shown.hint}</div> : null;
}
