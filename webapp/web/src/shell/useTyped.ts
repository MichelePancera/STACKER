/*
 * The text of a box where a wish or a message is written, kept on this computer until it is sent: a reload or a closed
 * window lost a long description (e2e/break_test.py, 2026-12-29). `about`: the box and what it is for. Emptied, it is
 * forgotten. For a form's many fields: editor/keptEdits.ts.
 */
import { useCallback, useEffect, useRef, useState, type SetStateAction } from "react";

const PREFIX = "stack-authoring.typed.";
const kept = (about: string) => { try { return localStorage.getItem(PREFIX + about) ?? ""; } catch { return ""; } };

export function useTyped(about: string, first = ""): [string, (text: string) => void] {
  const [text, setText] = useState(() => first || kept(about));
  const now = useRef(about);
  useEffect(() => {
    if (now.current === about) return;
    now.current = about;
    setText(kept(about));
  }, [about]);
  const type = useCallback((next: string) => {
    setText(next);
    try { if (next) localStorage.setItem(PREFIX + about, next); else localStorage.removeItem(PREFIX + about); } catch { /* storage blocked: in this page only */ }
  }, [about]);
  return [text, type];
}

/*
 * The same for a page with several texts being edited, by name (Rules, Instructions). Leaving the page inside the app forgets
 * them: it asks first, and the answer was to leave them. A closed window or a computer switched off doesn't come through there.
 */
const PAGE = "stack-authoring.page.";
const NONE: Record<string, string> = {};
export function useKeptTexts(about: string): [Record<string, string>, (next: SetStateAction<Record<string, string>>) => void] {
  const read = () => { try { return JSON.parse(localStorage.getItem(PAGE + about) ?? "null") as Record<string, string> ?? NONE; } catch { return NONE; } };
  const [held, setHeld] = useState(() => ({ about, texts: read() }));
  const current = held.about === about ? held : { about, texts: read() };
  if (current !== held) setHeld(current);
  useEffect(() => {
    try {
      if (Object.keys(current.texts).length) localStorage.setItem(PAGE + about, JSON.stringify(current.texts)); else localStorage.removeItem(PAGE + about);
    } catch { /* storage blocked: in this page only */ }
  }, [about, current.texts]);
  useEffect(() => () => { try { localStorage.removeItem(PAGE + about); } catch { /* nothing was kept */ } }, [about]);
  const set = useCallback((next: SetStateAction<Record<string, string>>) =>
    setHeld((h) => ({ ...h, texts: typeof next === "function" ? next(h.texts) : next })), []);
  return [current.texts, set];
}
