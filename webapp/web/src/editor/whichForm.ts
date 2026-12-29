/* "Just the words" or "All the fields": the form the person picked last, for the editor and for a question being written. */
import { useState } from "react";

const FIELDS_KEY = "stack-authoring.editor-form";

export function useAllFields(): [boolean, (all: boolean) => void] {
  const [allFields, setAllFields] = useState(() => { try { return localStorage.getItem(FIELDS_KEY) === "fields"; } catch { return false; } });
  return [allFields, (all) => {
    setAllFields(all);
    try { localStorage.setItem(FIELDS_KEY, all ? "fields" : "words"); } catch { /* this page only */ }
  }];
}
