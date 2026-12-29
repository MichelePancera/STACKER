/*
 * The hand editor's state: one box per section of the question (its label and text, as
 * the server's editor store keeps it: agents/editor_store.py), what each held at the last
 * save, and each box's own undo history (Michele, 2026-09-29: "for every field we should
 * have an undo button and also a button that goes back to before any edit").
 *
 * A typed change is recorded when the person leaves the box, not per keystroke; inside a
 * box the browser's own Ctrl+Z still undoes typing. A change made through a form (a PRT's
 * score, an input's type) is recorded at once. Restores are recorded too, so Undo can take
 * a restore back.
 */
import type { Section } from "../api";

export interface Box {
  label: string;
  body: string;
  /* What it held at the last save; null for a box added since (a new input, a new test). */
  saved: string | null;
  /* What it held before each recorded change, newest last. */
  history: string[];
}

export type EditAction =
  | { type: "load"; sections: Section[] }
  | { type: "fill"; sections: Section[] }
  | { type: "type"; label: string; body: string }
  | { type: "record"; label: string; before: string }
  | { type: "change"; label: string; body: string }
  | { type: "undo"; label: string }
  | { type: "restore"; label: string }
  | { type: "restoreAll" }
  | { type: "add"; sections: Section[] }
  | { type: "saved"; sent: Section[]; stored: Section[] };

function update(boxes: Box[], label: string, f: (b: Box) => Box): Box[] {
  return boxes.map((b) => (b.label === label ? f(b) : b));
}

export function editReducer(boxes: Box[], action: EditAction): Box[] {
  switch (action.type) {
    case "load":
      return action.sections.map((s) => ({ label: s.label, body: s.body, saved: s.body, history: [] }));
    case "fill": { // the short form made the whole question (editor/ShortForm.tsx): its sections and no others
      const saved = new Map(boxes.map((b) => [b.label, b.saved]));
      return action.sections.map((s) => ({ label: s.label, body: s.body, saved: saved.get(s.label) ?? null, history: [] }));
    }
    case "type": // typing: the text changes, the history waits until the box is left
      return update(boxes, action.label, (b) => ({ ...b, body: action.body }));
    case "record": // the box was left: what it held when entered becomes one undo step
      return update(boxes, action.label, (b) => (b.body === action.before ? b : { ...b, history: [...b.history, action.before] }));
    case "change": // a form's change, recorded at once
      return update(boxes, action.label, (b) => (b.body === action.body ? b : { ...b, body: action.body, history: [...b.history, b.body] }));
    case "undo":
      return update(boxes, action.label, (b) => (b.history.length ? { ...b, body: b.history[b.history.length - 1], history: b.history.slice(0, -1) } : b));
    case "restore": // back to the last save; a box added since goes away
      return boxes.flatMap((b) => (b.label !== action.label ? [b] : b.saved === null ? []
        : b.body === b.saved ? [b] : [{ ...b, body: b.saved, history: [...b.history, b.body] }]));
    case "restoreAll": // every box back to the last save; boxes added since go away
      return boxes.filter((b) => b.saved !== null).map((b) => (b.body === b.saved ? b : { ...b, body: b.saved!, history: [...b.history, b.body] }));
    case "saved": {
      // A save (or Add to bank) went through with `sent`; the question now stored is `stored`.
      // The last-save mark moves to what was stored, and each box shows it, unless the person
      // changed that box while the save was on its way: then their newer text stays, as an
      // unsaved change (found by the review of 2026-10-07: reloading every box lost it).
      const sentBody = new Map(action.sent.map((x) => [x.label, x.body]));
      const now = new Map(boxes.map((b) => [b.label, b]));
      const next: Box[] = action.stored.map((x) => {
        const b = now.get(x.label);
        const changedSince = b && b.body !== (sentBody.get(x.label) ?? b.body);
        return { label: x.label, body: changedSince ? b!.body : x.body, saved: x.body, history: b?.history ?? [] };
      });
      // A box typed into during the save that the stored question doesn't have stays, unsaved.
      const stored = new Set(action.stored.map((x) => x.label));
      for (const b of boxes) {
        if (!stored.has(b.label) && b.body.trim() && b.body !== (sentBody.get(b.label) ?? "")) {
          next.push({ ...b, saved: null });
        }
      }
      return next;
    }
    case "add": {
      const have = new Set(boxes.map((b) => b.label));
      const added = action.sections.filter((s) => !have.has(s.label)).map((s) => ({ label: s.label, body: s.body, saved: null, history: [] }));
      return added.length ? [...boxes, ...added] : boxes;
    }
  }
}

/* Whether a box differs from the last save. */
export const isChanged = (b: Box) => (b.saved === null ? b.body.trim() !== "" : b.body !== b.saved);

/* The sections as the server takes them. A box added since the last save and left empty isn't sent. */
export const sectionsOf = (boxes: Box[]): Section[] =>
  boxes.filter((b) => !(b.saved === null && !b.body.trim())).map((b) => ({ label: b.label, body: b.body }));

/* "INPUT ans1" -> "ans1"; "" when the label is of another kind. */
export const nameIn = (label: string, kind: string) => (label.startsWith(`${kind} `) ? label.slice(kind.length + 1) : "");
