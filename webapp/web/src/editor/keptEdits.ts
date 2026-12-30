/*
 * What was typed and never saved, kept on this computer: the computer switched off, the window closed by mistake, the
 * page broken. Opened again, the question has the edits back, still unsaved, and a line says so. Until 2026-12-29 only
 * the browser's "leave?" stood between an hour of typing and nothing.
 *
 * Kept a moment after each change, in localStorage, by page (`id`); forgotten once saved, or thrown away. Only the sections
 * that were changed, each with what it was changed from: a section somebody else changed meanwhile is named, to look at.
 * With the same page open in two windows, the first one keeps and the second neither keeps nor brings back: they would
 * take turns at writing over each other. The browser's lock says which is first, and lets go by itself in a crash.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { isChanged, type Box, type EditAction } from "./editState";

const PREFIX = "stack-authoring.unsaved.";
const WAIT_MS = 500;
const CLOSING_MS = 1500;
const MOST = 30;   // the oldest go first

interface Kept<X> { at: string; boxes: { label: string; body: string; saved: string | null }[]; extra?: X }

function read<X>(id: string): Kept<X> | null {
  try { return JSON.parse(localStorage.getItem(PREFIX + id) ?? "null") as Kept<X> | null; } catch { return null; }
}
function drop(id: string) { try { localStorage.removeItem(PREFIX + id); } catch { /* storage blocked: nothing was kept */ } }
function write<X>(id: string, kept: Kept<X>) {
  try {
    const others = Object.keys(localStorage).filter((k) => k.startsWith(PREFIX) && k !== PREFIX + id);
    if (others.length >= MOST) {
      const age = (k: string) => read(k.slice(PREFIX.length))?.at ?? "";
      others.sort((a, b) => age(a).localeCompare(age(b))).slice(0, others.length - MOST + 1).forEach((k) => localStorage.removeItem(k));
    }
    localStorage.setItem(PREFIX + id, JSON.stringify(kept));
  } catch { /* storage full or blocked: as before, only in this page */ }
}

/* What was typed while the page was turning into the question's own editor goes with it, under that page's `id`. */
export function handOverEdits(id: string, boxes: Box[]): boolean {
  const changed = boxes.filter(isChanged).map(({ label, body, saved }) => ({ label, body, saved }));
  if (changed.length) write(id, { at: new Date().toISOString(), boxes: changed });
  return changed.length > 0;
}

export interface BroughtBack<X> { at: string; clashes: string[]; extra?: X }

/* `extra`: what the page holds besides its boxes (the short form), or undefined when there is nothing of it to keep. */
export function useKeptEdits<X = never>(id: string, boxes: Box[], extra?: X) {
  const [back, setBack] = useState<BroughtBack<X> | null>(null);
  const [first, setFirst] = useState<boolean | null>(null);
  const said = useRef<{ id: string; tell: (first: boolean) => void; is: Promise<boolean> } | null>(null);
  if (said.current?.id !== id) {
    let tell = (_: boolean) => {};
    const is = new Promise<boolean>((resolve) => { tell = resolve; });
    said.current = { id, tell, is };
  }
  useEffect(() => {
    setBack(null);
    setFirst(null);
    let done = () => {};
    let gone = false;
    const mine = said.current!;
    const tell = (is: boolean) => { mine.tell(is); if (!gone) setFirst(is); };
    // A moment later: React's double mount in development would find its own first lock still held.
    const timer = window.setTimeout(() => {
      if (!navigator.locks) { tell(true); return; }
      // Waited for a moment: a window just closed lets go of it a little after (the edits weren't brought back, 2026-12-30).
      const enough = new AbortController();
      const until = window.setTimeout(() => enough.abort(), CLOSING_MS);
      navigator.locks.request(PREFIX + id, { signal: enough.signal }, () => {
        window.clearTimeout(until);
        tell(true);
        return gone ? undefined : new Promise<void>((resolve) => { done = resolve; });
      }).catch((e: unknown) => tell(!(e instanceof DOMException && e.name === "AbortError")));
    });
    return () => { gone = true; window.clearTimeout(timer); done(); };
  }, [id]);

  const changed = useMemo(() => boxes.filter(isChanged).map(({ label, body, saved }) => ({ label, body, saved })), [boxes]);
  const now = JSON.stringify({ changed, extra });
  const something = changed.length > 0 || extra !== undefined;
  const wasChanged = useRef("");   // the id something was changed under, in this visit
  useEffect(() => {
    if (!first) return;
    if (!something) {   // saved, or every change taken back
      if (wasChanged.current === id) { drop(id); wasChanged.current = ""; setBack(null); }
      return;
    }
    wasChanged.current = id;
    const keep = () => write<X>(id, { at: new Date().toISOString(), ...(JSON.parse(now) as { extra?: X }), boxes: changed });
    const timer = window.setTimeout(keep, WAIT_MS);
    window.addEventListener("pagehide", keep);   // closed before the moment had passed
    return () => { window.clearTimeout(timer); window.removeEventListener("pagehide", keep); };
    // `now` holds what changed and the extra.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [first, id, now, something]);

  /* Once the page has what is saved: the edits that never were, put back over it. */
  const bringBack = useCallback(async (saved: Box[], dispatch: (action: EditAction) => void): Promise<BroughtBack<X> | null> => {
    if (!(await said.current!.is)) return null;
    const kept = read<X>(id);
    if (!kept) return null;
    const have = new Map(saved.map((b) => [b.label, b]));
    const news = kept.boxes.filter((k) => (have.get(k.label)?.body ?? "") !== k.body);
    if (!news.length && kept.extra === undefined) { drop(id); return null; }
    for (const k of news) {
      if (have.has(k.label)) dispatch({ type: "change", label: k.label, body: k.body });
      else dispatch({ type: "add", sections: [{ label: k.label, body: k.body }] });
    }
    const found = { at: kept.at, extra: kept.extra, clashes: news.filter((k) => k.saved !== null && have.has(k.label) && have.get(k.label)!.saved !== k.saved).map((k) => k.label) };
    setBack(found);
    return found;
  }, [id]);
  const forget = useCallback(() => { drop(id); wasChanged.current = ""; setBack(null); }, [id]);
  return { back, bringBack, forget };
}
