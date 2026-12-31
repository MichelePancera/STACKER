/*
 * What is on its way into a bank. Add to bank used to hold its dialog, or its page, until GitHub had answered (Michele,
 * 2026-12-30: "we should be able to use the app as usual while adding"). Now it goes on by itself: a line in the corner,
 * on every page, says so (work/AddingTray.tsx), and what is refused stays there with its reason.
 *
 * It says "in your bank" only when it is: the bank's own branch moves when GitHub has taken the change, never before.
 * A thing being added is known by its `key`, so its button is busy wherever it is drawn again meanwhile.
 */
import { useEffect, useRef, useState, useSyncExternalStore } from "react";

export interface Adding {
  key: string;
  what: string;          // its name, as the page had it
  href: string;          // the page it was added from
  problem?: string;      // refused: the reason, in the server's words
  problems?: string[];
  anyway?: () => void;   // the refusal offers Add anyway
}

let all: Adding[] = [];
const listeners = new Set<() => void>();
const added = new Set<(key: string, result: unknown, what: string) => void>();
const set = (next: Adding[]) => { all = next; listeners.forEach((l) => l()); };
const subscribe = (l: () => void) => { listeners.add(l); return () => { listeners.delete(l); }; };

export const beginAdding = (one: Adding) => set([...all.filter((a) => a.key !== one.key), one]);
export const refuseAdding = (key: string, why: Pick<Adding, "problem" | "problems" | "anyway">) => set(all.map((a) => (a.key === key ? { ...a, ...why } : a)));
export const forgetAdding = (key: string) => set(all.filter((a) => a.key !== key));
export function finishAdding(key: string, result: unknown) {
  const what = all.find((a) => a.key === key)?.what ?? "it";
  forgetAdding(key);
  added.forEach((l) => l(key, result, what));
}

export const useAllAdding = () => useSyncExternalStore(subscribe, () => all);
export const useIsAdding = (key: string) => useAllAdding().some((a) => a.key === key && !a.problem);

/*
 * What was last added from a page since the person's last message, for the chat: its answer, written before that or meanwhile,
 * went on calling it a draft and asking whether to add it (T57, T58, 2026-12-31). A review's own add is told by the conversation.
 */
export function useAddedSince(messages: number): string | null {
  const [last, setLast] = useState<{ what: string; messages: number } | null>(null);
  const now = useRef(messages);
  useEffect(() => { now.current = messages; });
  useEffect(() => {
    const l = (key: string, _result: unknown, what: string) => { if (!key.startsWith("review|")) setLast({ what, messages: now.current }); };
    added.add(l);
    return () => { added.delete(l); };
  }, []);
  return last && last.messages === messages ? last.what : null;
}

/* Told whenever something is in, whatever page it went from: a list on screen reads itself again (T57, 2026-12-31: old counts). */
export function useAnyAdded(tell: () => void) {
  const now = useRef(tell);
  useEffect(() => { now.current = tell; });
  useEffect(() => {
    const l = () => now.current();
    added.add(l);
    return () => { added.delete(l); };
  }, []);
}

/* Told when `key` is in, however it was started: from here, or from a page left meanwhile. */
export function useAdded(key: string, tell: (result: unknown) => void) {
  const now = useRef(tell);
  useEffect(() => { now.current = tell; });
  useEffect(() => {
    const l = (which: string, result: unknown) => { if (which === key) now.current(result); };
    added.add(l);
    return () => { added.delete(l); };
  }, [key]);
}
