/*
 * Where the student preview shows, and whether it does (Michele, 2026-10-14: "every instance
 * of a preview hidable, just like the chat and the edit by hand, and openable in a separate
 * window").
 *
 * - Hide is one choice for every page (the question, the editor, the AI author's), kept in
 *   this browser like the chat's: hidden on the question page, still hidden after Edit.
 * - In its own window (shell/Keep.tsx), the page shows a line saying so, with Bring it back.
 *   Bringing it back also shows it, whatever Hide said.
 * The preview's own bar has the buttons (PreviewBarActions); a page's line has the way back.
 */
import { useSyncExternalStore, type ReactNode } from "react";
import { Button } from "../components/ui";
import { Keep, useKeptWindows, useOwnWindow } from "../shell/Keep";

/* The id every page keeps the preview under, so it moves from page to page and into its window. */
export const PREVIEW_ID = "student-preview";

const HIDDEN_KEY = "stack-authoring.preview-hidden";
const listeners = new Set<() => void>();
let hidden = (() => { try { return localStorage.getItem(HIDDEN_KEY) === "1"; } catch { return false; } })();

export function setPreviewHidden(next: boolean): void {
  hidden = next;
  try { localStorage.setItem(HIDDEN_KEY, next ? "1" : "0"); } catch { /* fine: this window only */ }
  listeners.forEach((l) => l());
}

/* Whether the person hid the preview (the same on every page). */
export function usePreviewHidden(): boolean {
  return useSyncExternalStore((l) => { listeners.add(l); return () => listeners.delete(l); }, () => hidden);
}

/* Where the preview is: on the page, hidden, or in its own window. */
export function usePreviewPlace(): "page" | "hidden" | "window" {
  const windows = useKeptWindows();
  const isHidden = usePreviewHidden();
  if (windows?.away[PREVIEW_ID]) return "window";
  return isHidden ? "hidden" : "page";
}

/* Opens the preview in its own window; shows it first if it was hidden, so its page draws it. */
export function useOpenPreviewWindow(): () => boolean {
  const windows = useKeptWindows();
  return () => {
    if (!windows) return false;
    const opened = windows.open(PREVIEW_ID);
    if (opened) setPreviewHidden(false);
    return opened;
  };
}

/* The preview's own bar: Hide and Open in its own window on a page; Bring it back in its window. */
export function PreviewBarActions() {
  const windows = useKeptWindows();
  const own = useOwnWindow();
  const openWindow = useOpenPreviewWindow();
  if (!windows) return null;
  if (own) {
    return <Button kind="quiet" size="sm" icon="external" onClick={() => windows.bringBack(PREVIEW_ID)}>Back into the app</Button>;
  }
  return (
    <div className="row-s">
      <Button kind="quiet" size="sm" icon="external" onClick={openWindow} label="Open the preview in its own window">Own window</Button>
      <Button kind="quiet" size="sm" icon="eye" onClick={() => setPreviewHidden(true)} label="Hide the preview">Hide</Button>
    </div>
  );
}

/* The line a page shows in the preview's place while it is hidden or in its own window. */
export function PreviewAwayLine({ place }: { place: "hidden" | "window" }) {
  const windows = useKeptWindows();
  const openWindow = useOpenPreviewWindow();
  return (
    <div className="preview-away" role="status">
      <span className="muted small">{place === "window" ? "The preview is in its own window." : "The preview is hidden."}</span>
      <div className="row-s">
        {place === "window" ? (
          <Button size="sm" icon="eye" onClick={() => windows?.bringBack(PREVIEW_ID)}>Bring it back</Button>
        ) : <>
          <Button size="sm" icon="eye" onClick={() => setPreviewHidden(false)}>Show preview</Button>
          <Button kind="quiet" size="sm" icon="external" onClick={openWindow}>Open in its own window</Button>
        </>}
      </div>
    </div>
  );
}

/*
 * The preview where a page puts it: drawn, or the line instead. In its own window the page
 * still draws it (an empty slot here), so it keeps following the page. `title` names the
 * window after the question.
 */
export function PreviewPlace({ title, children }: { title: string; children: ReactNode }) {
  const place = usePreviewPlace();
  return <>
    {place === "page" ? null : <PreviewAwayLine place={place} />}
    {place === "hidden" ? null : <Keep id={PREVIEW_ID} title={`Preview: ${title}`}>{children}</Keep>}
  </>;
}
