/*
 * A bank's requests and drafts (issue #5), read from GitHub through the server. What was
 * read is kept and shown at once when a page opens, and the page asks GitHub again anyway
 * (Michele, 2026-10-28: a batch makes its issues and drafts on the server, out of this
 * page's sight, and the lists showed the morning's until the app was closed). Reads a few
 * seconds apart share one answer, so the parts of one page don't ask twice. Anything this
 * tab changes (a new request, a comment, Start working on this, Read the bank again)
 * forgets what was kept.
 */
import { useCallback, useEffect, useState } from "react";
import { ApiError, workApi, type DraftItem, type RequestItem } from "../api";
import { hrefFor } from "../shell/pages";

type Kept<T> = Map<string, { answer: Promise<T>; at: number }>;
const requestLists: Kept<{ requests: RequestItem[]; me: string }> = new Map();
const draftLists: Kept<{ drafts: DraftItem[]; me: string }> = new Map();
/* Within this long, a read takes the last one's answer instead of asking GitHub again. */
export const FRESH_MS = 5000;

function kept<T>(store: Kept<T>, key: string, read: () => Promise<T>): Promise<T> {
  const found = store.get(key);
  if (found && Date.now() - found.at < FRESH_MS) return found.answer;
  const answer = read();
  const entry = { answer, at: Date.now() };
  answer.catch(() => { if (store.get(key) === entry) store.delete(key); });
  store.set(key, entry);
  return answer;
}

/* Something changed this bank's requests or drafts: the next page that shows them asks GitHub again. */
export function forgetBankWork(bank: string): void {
  for (const key of [...requestLists.keys()]) if (key.startsWith(`${bank}\n`)) requestLists.delete(key);
  draftLists.delete(bank);
  window.dispatchEvent(new CustomEvent("bank-work-changed", { detail: bank }));
}

interface Loaded<T> { data: T | null; error: ApiError | null; reload: () => void }

function useKept<T>(bank: string, key: string, read: (bank: string) => Promise<T>, store: Kept<T>): Loaded<T> {
  const [state, setState] = useState<{ data: T | null; error: ApiError | null; for: string }>({ data: null, error: null, for: "" });
  const [round, setRound] = useState(0);
  useEffect(() => {
    let live = true;
    // What was read before shows while GitHub is asked again (an older answer never overwrites a newer one).
    const before = store.get(key);
    const asked = kept(store, key, () => read(bank));
    if (before && before.answer !== asked) {
      before.answer.then((data) => { if (live) setState((s) => (s.for === key ? s : { data, error: null, for: key })); }, () => undefined);
    }
    asked.then(
      (data) => { if (live) setState({ data, error: null, for: key }); },
      (e) => { if (live) setState({ data: null, error: e instanceof ApiError ? e : new ApiError(0, String(e)), for: key }); },
    );
    return () => { live = false; };
  }, [bank, key, round, read, store]);
  // Another page changed this bank's work (a comment, a new draft): read it again.
  useEffect(() => {
    const changed = (e: Event) => { if ((e as CustomEvent).detail === bank) setRound((r) => r + 1); };
    window.addEventListener("bank-work-changed", changed);
    return () => window.removeEventListener("bank-work-changed", changed);
  }, [bank]);
  const reload = useCallback(() => { store.delete(key); setRound((r) => r + 1); }, [key, store]);
  const fresh = state.for === key;
  return { data: fresh ? state.data : null, error: fresh ? state.error : null, reload };
}

const readOpen = (bank: string) => workApi.requests(bank, "open");
const readClosed = (bank: string) => workApi.requests(bank, "closed");

export function useRequests(bank: string, state: "open" | "closed" = "open") {
  return useKept(bank, `${bank}\n${state}`, state === "open" ? readOpen : readClosed, requestLists);
}

/* The bank's drafts, kept like useDrafts's, for a menu that asks only when opened. */
export function readDrafts(bank: string): Promise<{ drafts: DraftItem[]; me: string }> {
  return kept(draftLists, bank, () => workApi.drafts(bank));
}

export function useDrafts(bank: string) {
  return useKept(bank, bank, workApi.drafts, draftLists);
}

/* A person as GitHub names them (their login), and "You" for the person using the app. */
export function personName(login: string, me: string): string {
  return login && login === me ? "You" : login;
}

/* How long ago, in words: "today", "yesterday", "3 days ago", else the date. */
export function sinceWords(iso: string): string {
  if (!iso) return "";
  const then = new Date(iso);
  if (Number.isNaN(then.getTime())) return iso.slice(0, 10);
  const days = Math.floor((Date.now() - then.getTime()) / 86_400_000);
  if (days <= 0) return "today";
  if (days === 1) return "yesterday";
  if (days < 7) return `${days} days ago`;
  return then.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

/* An issue's page (its address from the page list). */
export function requestHref(bank: string, n: number): string {
  return hrefFor("request", { bank, number: n });
}
