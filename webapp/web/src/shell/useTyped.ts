/*
 * The text of a box where a wish or a message is written, kept on this computer until it is sent: a reload or a closed
 * window lost a long description (e2e/break_test.py, 2026-12-29). `about`: the box and what it is for. Emptied, it is
 * forgotten. For a form's many fields: editor/keptEdits.ts.
 */
import { useCallback, useEffect, useRef, useState } from "react";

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
