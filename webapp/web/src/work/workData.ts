/*
 * A bank's requests and drafts (issue #5), read from GitHub through the server.
 *
 * WHEN IT READS (Michele, 2026-11-09: "load in the background, keep it, a refresh button,
 * and keep it from one session to the next"):
 *   - the last answer for each list is remembered in this browser (remembered.ts), so a page
 *     shows it at once, even right after the app was opened again;
 *   - the page asks GitHub again anyway, in the background (Michele, 2026-10-28: a batch makes
 *     its issues and drafts on the server, out of this page's sight, and the lists showed the
 *     morning's until the app was closed), and swaps in the answer when it comes;
 *   - reads a few seconds apart share one answer, so the parts of one page don't ask twice;
 *   - anything this tab changes (a new request, a comment, Start working on this, Read the
 *     bank again, the refresh button) asks again, keeping the old list on screen meanwhile.
 * A failed read keeps the list read before on screen and says so; with nothing to show, the
 * page shows its error card.
 */
import { useCallback, useEffect, useState } from "react";
import { ApiError, workApi, type DraftItem, type RequestItem } from "../api";
import { recall, remember } from "../remembered";
import { hrefFor } from "../shell/pages";

/* One kind of list: its name in storage, and the reads out (or just answered) by key. */
interface Store<T> {
  name: string;
  asking: Map<string, { answer: Promise<T>; at: number }>;
}
const requestLists: Store<{ requests: RequestItem[]; me: string }> = { name: "requests", asking: new Map() };
const draftLists: Store<{ drafts: DraftItem[]; me: string }> = { name: "drafts", asking: new Map() };
/* Within this long, a read takes the last one's answer instead of asking GitHub again. */
export const FRESH_MS = 5000;

const storedAs = (store: { name: string }, key: string) => `${store.name}:${key}`;

function kept<T>(store: Store<T>, key: string, read: () => Promise<T>): Promise<T> {
  const found = store.asking.get(key);
  if (found && Date.now() - found.at < FRESH_MS) return found.answer;
  const answer = read().then((data) => { remember(storedAs(store, key), data); return data; });
  const entry = { answer, at: Date.now() };
  answer.catch(() => { if (store.asking.get(key) === entry) store.asking.delete(key); });
  store.asking.set(key, entry);
  return answer;
}

/* Something changed this bank's requests or drafts: every page showing them asks GitHub again. */
export function forgetBankWork(bank: string): void {
  for (const key of [...requestLists.asking.keys()]) if (key.startsWith(`${bank}\n`)) requestLists.asking.delete(key);
  draftLists.asking.delete(bank);
  window.dispatchEvent(new CustomEvent("bank-work-changed", { detail: bank }));
}

export interface Loaded<T> {
  /* The list on screen: the latest answer, else the one remembered from before; null when none yet. */
  data: T | null;
  /* When `data` was read; null with no data. */
  readAt: number | null;
  /* GitHub is being asked (the list on screen stays meanwhile). */
  refreshing: boolean;
  /* The read failed and there is nothing to show: the page's error card. */
  error: ApiError | null;
  /* The read failed but an older list is on screen: said beside it. */
  refreshFailed: ApiError | null;
  /* Ask GitHub again now (Try again, the refresh button). */
  reload: () => void;
}

function useKept<T>(bank: string, key: string, read: (bank: string) => Promise<T>, store: Store<T>): Loaded<T> {
  const [state, setState] = useState<{ for: string; error: ApiError | null; asking: boolean }>({ for: "", error: null, asking: true });
  const [round, setRound] = useState(0);
  useEffect(() => {
    let live = true;
    setState((s) => (s.for === key && s.asking && !s.error ? s : { for: key, error: null, asking: true }));
    kept(store, key, () => read(bank)).then(
      () => { if (live) setState({ for: key, error: null, asking: false }); },
      (e) => { if (live) setState({ for: key, error: e instanceof ApiError ? e : new ApiError(0, String(e)), asking: false }); },
    );
    return () => { live = false; };
  }, [bank, key, round, read, store]);
  // Another page changed this bank's work (a comment, a new draft): read it again.
  useEffect(() => {
    const changed = (e: Event) => { if ((e as CustomEvent).detail === bank) setRound((r) => r + 1); };
    window.addEventListener("bank-work-changed", changed);
    return () => window.removeEventListener("bank-work-changed", changed);
  }, [bank]);
  const reload = useCallback(() => { store.asking.delete(key); setRound((r) => r + 1); }, [key, store]);
  const mine = state.for === key;
  const shown = recall<T>(storedAs(store, key));
  const error = mine ? state.error : null;
  return {
    data: shown?.data ?? null,
    readAt: shown?.at ?? null,
    refreshing: !mine || state.asking,
    error: shown ? null : error,
    refreshFailed: shown ? error : null,
    reload,
  };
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
