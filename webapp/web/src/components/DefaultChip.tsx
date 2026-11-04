/*
 * Yours against the default (docs/ui_restructure.md section 5; issues #27, #13): one small
 * mark, used the same way wherever a person can change what the app ships with: a Pipeline
 * box (against its recommended model and effort), an instruction part, a reference page, a
 * rule. "Your copy · differs from the default · Back to default". Nothing when it doesn't
 * differ. A real side-by-side difference view comes later.
 *
 * `onReset`: the page's own way back to the default (it asks first, if it should); without
 * one, the mark only says it. `busy`: the reset is under way.
 */
import { Badge } from "./ui";

export function DefaultChip({ changed, onReset, busy, label = "Your copy", resetLabel = "Back to default" }:
  { changed: boolean; onReset?: () => void; busy?: boolean; label?: string; resetLabel?: string }) {
  if (!changed) return null;
  return (
    <span className="default-chip">
      <Badge tone="accent">{label}</Badge>
      <span className="muted small">differs from the default</span>
      {onReset ? (
        <button type="button" className="link-btn small" onClick={onReset} disabled={busy}>
          {busy ? "Going back…" : resetLabel}
        </button>
      ) : null}
    </span>
  );
}
