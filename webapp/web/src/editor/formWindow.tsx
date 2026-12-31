/*
 * The editor's form in a window of its own (Michele, 2026-12-31), beside the preview's and the chat's. The page draws it there
 * straight away, not through <Keep> (shell/Keep.tsx): a form's boxes must follow each key press as it is typed.
 *
 * Moving on to another question's form, or from a blank one to its draft after the first save, keeps the window: the next form
 * takes it within a moment. Leaving the editor closes it.
 */
import { useEffect, useSyncExternalStore, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { Button } from "../components/ui";
import { keepDressed, openOwnPage } from "../shell/Keep";

let now: { win: Window; into: HTMLElement } | null = null;
let forms = 0;
const heard = new Set<() => void>();
const set = (next: typeof now) => { now = next; heard.forEach((tell) => tell()); };
const listen = (tell: () => void) => { heard.add(tell); return () => { heard.delete(tell); }; };

export function openFormWindow(): boolean {
  if (now && !now.win.closed) { now.win.focus(); return true; }
  return openOwnPage("form", { width: 820, height: 960 }, (win, into) => {
    set({ win, into });
    const undress = keepDressed([win]);
    const over = () => { window.clearInterval(watch); undress(); if (now?.win === win) set(null); };
    win.addEventListener("pagehide", over);
    const watch = window.setInterval(() => { if (win.closed) over(); }, 500);
  });
}

export function bringFormBack(): void {
  const win = now?.win;
  set(null);
  win?.close();
}

/* The form's own window while it is in one, else null. `title`: the question's name, for the window's. */
export function useFormWindow(title: string): Window | null {
  const away = useSyncExternalStore(listen, () => now);
  useEffect(() => {
    forms += 1;
    return () => { forms -= 1; window.setTimeout(() => { if (!forms) bringFormBack(); }, 1500); };
  }, []);
  useEffect(() => { if (away) { away.win.document.title = `Editing: ${title}`; away.into.setAttribute("aria-label", away.win.document.title); } }, [away, title]);
  return away?.win ?? null;
}

/* The form where it is now: here, or in its window, with a line in its place. */
export function FormPlace({ children }: { children: ReactNode }) {
  const away = useSyncExternalStore(listen, () => now);
  if (!away) return <>{children}</>;
  return (
    <>
      <div className="preview-away" role="status">
        <span className="muted small">The form is in its own window.</span>
        <div className="row-s">
          <Button kind="quiet" size="sm" icon="external" onClick={() => away.win.focus()}>Go to it</Button>
          <Button size="sm" icon="eye" onClick={bringFormBack} label="Bring the form back">Bring it back</Button>
        </div>
      </div>
      {createPortal(<>
        <div className="form-window__bar"><Button kind="quiet" size="sm" icon="external" onClick={bringFormBack}>Back into the app</Button></div>
        {children}</>, away.into)}
    </>
  );
}
