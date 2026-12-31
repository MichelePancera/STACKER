/* The way from the short form of a question to all its fields and back, quiet: which one opens is Settings › Display's (editor/whichForm.ts). */
import { opensInAllFields } from "./whichForm";

export function WhichFields({ all, show }: { all: boolean; show: (all: boolean) => void }) {
  if (all && opensInAllFields()) return null;
  return <button type="button" className="link-btn small" onClick={() => show(!all)}>{all ? "Show only the text and the answers" : "Show all the fields"}</button>;
}
