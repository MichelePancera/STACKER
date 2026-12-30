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
 * And every control (a button, a link, a box to fill in): what it is and does, from shell/explain.ts. The browser's own
 * `title` is shown this way too, so an explanation always looks the same and comes as soon.
 *
 * Mounted once, in the shell: no page marks its words. A click or a key hides the line. A scroll under the pointer
 * hides it too, and the wait starts again: the line comes once the page is still. A scroll elsewhere (a chat being written) changes nothing.
 */
import { useEffect, useRef, useState, type ReactNode } from "react";
import { controlAt, explanationOf, readAssistants, roleOf } from "./explain";
import words from "./hints.json";

const WAIT_MS = 700;
const LOOK_UP = 4;   // how many parents are tried: a word's own <b> or <span>, its button, its label
const SHOWN_MS = 8000;   // a line read long ago is only in the way: a tester found one lying over the message box (2026-12-30)
const LONGEST = 40;  // longer text is a sentence, not a word

const HINTS = new Map(Object.entries(words).filter(([word]) => !word.startsWith("_"))
  .map(([word, hint]) => [word.toLowerCase(), hint]));

function hintFor(text: string): string | undefined {
  const word = text.trim().replace(/\s+/g, " ").toLowerCase();
  return HINTS.get(word) ?? roleOf(word);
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

/* What the pointer rests on: a control with its line, else a word of ours. */
function under(target: EventTarget | null): { at: Element; hint: string } | null {
  const control = controlAt(target);
  const hint = control ? explanationOf(control) : "";
  if (control && hint) return { at: control, hint };
  const titled = target instanceof Element ? target.closest<HTMLElement>("[title], [data-title]") : null;
  const said = titled && !titled.closest("iframe") ? titled.title || titled.dataset.title : "";
  return (titled && said ? { at: titled, hint: said } : null) ?? wordAt(target);
}

/* The browser would show the same `title` a second time, later and in its own way: put aside while ours is up. */
function titlesAside(at: Element): () => void {
  const aside = [at.closest<HTMLElement>("[title]"), ...at.querySelectorAll<HTMLElement>("[title]")].filter((e): e is HTMLElement => !!e?.title);
  aside.forEach((e) => { e.dataset.title = e.title; e.removeAttribute("title"); });
  return () => aside.forEach((e) => { if (!e.title && e.dataset.title) e.title = e.dataset.title; delete e.dataset.title; });
}

/* Whether a line put right below `box` would lie over a place where one writes. */
function overWriting(box: DOMRect, at: Element): boolean {
  return [...document.querySelectorAll<HTMLElement>("textarea, input:not([type=checkbox]):not([type=radio]), [contenteditable=true]")].some((e) => {
    if (e === at || e.contains(at)) return false;
    const r = e.getBoundingClientRect();
    return r.width > 0 && r.top < box.bottom + 46 && r.bottom > box.bottom && r.left < box.left + 320 && r.right > box.left;
  });
}

export function WordHints() {
  const [shown, setShown] = useState<{ hint: string; left: number; top: number; above: boolean } | null>(null);
  const resting = useRef<Element | null>(null);
  useEffect(() => {
    readAssistants();
    let timer = 0, putBack = () => {}, again = () => {};
    const hide = () => { window.clearTimeout(timer); putBack(); putBack = () => {}; resting.current = null; setShown(null); };
    const over = (e: MouseEvent) => {
      const found = under(e.target);
      if ((found?.at ?? null) === resting.current) return;
      hide();
      if (!found) return;
      resting.current = found.at;
      putBack = titlesAside(found.at);
      wait(found);
    };
    const wait = (found: { at: Element; hint: string }) => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => {
        if (!found.at.matches(":hover")) return hide();   // scrolled away, or gone from the page
        const box = found.at.getBoundingClientRect();
        // Below it, kept inside the window (the line is at most 320 px wide). A tall box (the text of a question) or one at the foot
        // of the window: above it, never over what one is writing.
        const above = box.height > 90 || box.bottom > window.innerHeight - 90 || overWriting(box, found.at);
        setShown({ hint: found.hint, left: Math.max(8, Math.min(box.left, window.innerWidth - 328)), above: above && box.top > 60,
          top: above && box.top > 60 ? box.top - 6 : Math.min(box.bottom + 6, window.innerHeight - 80) });
        timer = window.setTimeout(() => setShown(null), SHOWN_MS);
      }, WAIT_MS);
      again = () => wait(found);
    };
    const scrolled = (e: Event) => {
      if (!resting.current || !(e.target instanceof Node) || !e.target.contains(resting.current)) return;
      setShown(null);
      again();
    };
    document.addEventListener("mouseover", over);
    document.addEventListener("mousedown", hide, true);
    document.addEventListener("keydown", hide, true);
    window.addEventListener("scroll", scrolled, true);
    return () => {
      hide();
      document.removeEventListener("mouseover", over);
      document.removeEventListener("mousedown", hide, true);
      document.removeEventListener("keydown", hide, true);
      window.removeEventListener("scroll", scrolled, true);
    };
  }, []);
  return shown ? <div className={`word-hint${shown.above ? " is-above" : ""}`} role="tooltip" style={{ left: shown.left, top: shown.top }}>{shown.hint}</div> : null;
}
