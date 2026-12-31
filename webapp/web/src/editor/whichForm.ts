/*
 * The form a question opens in, in the editor and while it is being written: every STACK field, or only the text, the right
 * answer and what each answer is told. Asked once, the first time the app opens ("Have you written STACK questions before?",
 * shell/Overview.tsx), and changed in Settings › Display (Michele, 2026-12-31: the two buttons on the form, "Just the words"
 * and "All the fields", confused). From the short one, "Show all the fields" shows them for this visit of the app only.
 */
import { useState } from "react";

const DEFAULT_KEY = "stack-authoring.editor-form";
const NOW_KEY = "stack-authoring.editor-form-now";

export function opensInAllFields(): boolean {
  try { return localStorage.getItem(DEFAULT_KEY) !== "words"; } catch { return true; }
}
/* Whether the person ever said. */
export function formChosen(): boolean {
  try { return localStorage.getItem(DEFAULT_KEY) !== null; } catch { return true; }
}
export function chooseForm(all: boolean): void {
  try { localStorage.setItem(DEFAULT_KEY, all ? "fields" : "words"); sessionStorage.removeItem(NOW_KEY); } catch { /* as it was */ }
}

export function useAllFields(): [boolean, (all: boolean) => void] {
  const [allFields, setAllFields] = useState(() => {
    try { const now = sessionStorage.getItem(NOW_KEY); return now ? now === "fields" : opensInAllFields(); } catch { return true; }
  });
  return [allFields, (all) => {
    setAllFields(all);
    try { sessionStorage.setItem(NOW_KEY, all ? "fields" : "words"); } catch { /* this page only */ }
  }];
}
