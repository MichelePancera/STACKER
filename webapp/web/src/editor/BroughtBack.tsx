/* The line over a form whose unsaved edits came back (editor/keptEdits.ts). */
import { Button, Icon } from "../components/ui";

const NAMES: Record<string, string> = { QUESTIONVARIABLES: "Question variables", QUESTIONTEXT: "Question text", GENERALFEEDBACK: "General feedback", QUESTIONNOTE: "Question note", SETTINGS: "the settings" };

function when(iso: string) {
  const at = new Date(iso), time = at.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return at.toDateString() === new Date().toDateString() ? `at ${time}` : `on ${at.toLocaleDateString([], { day: "numeric", month: "long" })} at ${time}`;
}

export function BroughtBackLine({ at, clashes = [], names = {}, what = "question", onThrowAway }: { at: string; clashes?: string[]; names?: Record<string, string>; what?: string; onThrowAway: () => void }) {
  const changed = clashes.map((c) => names[c] ?? NAMES[c] ?? c.replace(/^INPUT /, "the box ").replace(/^PRT /, "the marking tree ").replace(/^QTEST /, "question test "));
  return (
    <div className={clashes.length ? "banner banner--warning" : "banner banner--info"} role="status">
      <Icon name={clashes.length ? "alert" : "clock"} />
      <div className="banner__text">What you wrote {when(at)} and never saved is back.
        {changed.length ? ` The ${what} has changed since then: look at ${changed.join(", ")} before you save.` : null}</div>
      <Button size="sm" kind="quiet" onClick={onThrowAway}>Throw it away</Button>
    </div>
  );
}
