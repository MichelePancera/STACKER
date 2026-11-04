/*
 * One folded section of an editor's form (the hand editor's, the plan editor's): its name,
 * a hint, a summary on the right, and its box's Undo and Back to last save (Michele,
 * 2026-09-29: every field has its own undo and a way back to before any edit).
 */
import type { ReactNode } from "react";
import { Button } from "../components/ui";
import { isChanged, type Box, type EditAction } from "./editState";

export function EditorSection({ id, name, hint, summary, open, onToggle, boxes, dispatch, children }: {
  id: string; name: string; hint: string; summary: ReactNode; open: boolean; onToggle: (open: boolean) => void;
  boxes: Box[]; dispatch: (a: EditAction) => void; children: ReactNode;
}) {
  const changed = boxes.some(isChanged);
  const one = boxes.length === 1 ? boxes[0] : null;
  return (
    <details className="ed-sec" id={`sec-${id}`} open={open} onToggle={(e) => onToggle((e.target as HTMLDetailsElement).open)}>
      <summary>
        <h2 className="ed-sec__title">{name}{changed ? <><span className="changed-dot" title="Changed, not saved" /><span className="sr-only"> (changed, not saved)</span></> : null}</h2>
        <span className="ed-sec__hint">{hint}</span>
        <span className="fold__sum">{summary}</span>
      </summary>
      <div className="ed-sec__body">
        {one ? (
          <div className="ed-sec__tools">
            <Button kind="quiet" size="sm" icon="undo" disabled={!one.history.length} onClick={() => dispatch({ type: "undo", label: one.label })}
              label={`Undo the last change to ${name}`}>Undo</Button>
            {one.saved !== null ? (
              <Button kind="quiet" size="sm" disabled={one.body === one.saved} onClick={() => dispatch({ type: "restore", label: one.label })}
                label={`${name}: back to the last save`}>Back to last save</Button>
            ) : (
              <Button kind="quiet" size="sm" icon="trash" onClick={() => dispatch({ type: "restore", label: one.label })}
                label={`${name}: remove it, it isn't saved yet`}>Remove (not saved yet)</Button>
            )}
          </div>
        ) : null}
        {children}
      </div>
    </details>
  );
}
