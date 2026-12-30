/*
 * "All the fields" or "Just the words": the form a question opens in, in the editor and while it is being written. All the
 * fields unless Settings › Display says otherwise (Michele, 2026-12-30). The two buttons on the form change it for this
 * visit of the app only: a look at the other form is no change of habit.
 */
import { useState } from "react";

const DEFAULT_KEY = "stack-authoring.editor-form";
const NOW_KEY = "stack-authoring.editor-form-now";

export function opensInAllFields(): boolean {
  try { return localStorage.getItem(DEFAULT_KEY) !== "words"; } catch { return true; }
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
