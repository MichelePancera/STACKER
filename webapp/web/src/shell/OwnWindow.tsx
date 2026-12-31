/*
 * "Own window": the same button on the chat, the preview and the editor's form, at the top right of each, tinted so that it is
 * seen; and a line that says so once (Michele, 2026-12-31: "it should be clearer that the chat, the preview and the editing part
 * can be moved into windows of their own; now a first-time user hardly notices").
 */
import { useSyncExternalStore } from "react";
import { Button, Icon } from "../components/ui";

const TOLD_KEY = "stack-authoring.window-tip";
const heard = new Set<() => void>();
const told = () => { try { return localStorage.getItem(TOLD_KEY) === "1"; } catch { return true; } };
function tellOnce(): void {
  if (told()) return;
  try { localStorage.setItem(TOLD_KEY, "1"); } catch { /* said again next time */ }
  heard.forEach((tell) => tell());
}
const listen = (tell: () => void) => { heard.add(tell); return () => { heard.delete(tell); }; };

/* `what`: "chat", "preview", "form". */
export function OwnWindowButton({ what, onOpen }: { what: string; onOpen: () => void }) {
  return (
    <button type="button" className="btn btn--sm btn--window" aria-label={`Own window: open the ${what} in its own window`}
      title={`Move the ${what} to a window of its own: beside this one, or on another screen`} onClick={() => { tellOnce(); onOpen(); }}>
      <Icon name="external" /><span>Own window</span>
    </button>
  );
}

/* Once, on the first question opened in the editor; while it shows, the buttons it speaks of are ringed. */
export function OwnWindowTip() {
  const seen = useSyncExternalStore(listen, told);
  if (seen) return null;
  return (
    <div className="window-tip" role="note">
      <Icon name="external" />
      <span>Two screens, or little room? <b>Own window</b> moves the form, the preview or the chat out of this one. They stay in step.</span>
      <Button size="sm" kind="quiet" onClick={tellOnce}>Got it</Button>
    </div>
  );
}
