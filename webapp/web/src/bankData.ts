/*
 * A bank's question list, read once and shared by the list and the question pages
 * (going from one to the other doesn't read the bank again). The server itself
 * downloads each bank once and then reads it locally (agents/app_service.py's
 * BankBrowser); "Read the bank again" forgets both, and the bank's issues and drafts
 * (work/workData.ts) with them.
 *
 * The last list read is remembered in this browser (remembered.ts), so after the app is
 * opened again the list shows at once while the bank is read in the background (Michele,
 * 2026-11-09). A bank that no longer exists (404) is forgotten.
 */
import { useCallback, useEffect, useState } from "react";
import { api, ApiError, type Bank, type QuestionItem, type Version } from "./api";
import { forgetRemembered, recall, remember } from "./remembered";
import { hrefFor } from "./shell/pages";
import { forgetBankWork } from "./work/workData";

interface Listing {
  questions: QuestionItem[];
  readAt: number; // when the list was read, for "read 2 min ago"
}

const listings = new Map<string, Promise<Listing>>();
const storedAs = (bank: string) => `questions:${bank}`;

function listing(bank: string): Promise<Listing> {
  let found = listings.get(bank);
  if (!found) {
    found = api.questions(bank).then((r) => {
      const read = { questions: r.questions, readAt: Date.now() };
      remember(storedAs(bank), read);
      return read;
    });
    found.catch((e) => {
      listings.delete(bank);
      if (e instanceof ApiError && e.status === 404) forgetRemembered(storedAs(bank));
    });
    listings.set(bank, found);
  }
  return found;
}

/*
 * A move or a delete this app just made, written into the remembered list at once: the list
 * stays on screen while the bank is read again (forgetBankListing), and without this its rows
 * kept the old addresses meanwhile, so a click opened a question that was no longer there
 * (the browser test's move-and-delete, 2026-11-09). `moved`: old path -> new path, as the
 * server gives it; `category`: where they went.
 */
export function applyToRememberedList(bank: string, action: "move" | "delete", paths: string[],
  moved: Record<string, string>, category: string): void {
  const kept = recall<Listing>(storedAs(bank));
  if (!kept) return;
  const gone = new Set(paths);
  const questions = action === "delete"
    ? kept.data.questions.filter((q) => !gone.has(q.path))
    : kept.data.questions.map((q) => (moved[q.path] ? { ...q, path: moved[q.path], category } : q));
  remember(storedAs(bank), { ...kept.data, questions });
}

/* The lists on screen, told when their bank's is forgotten. */
const listeners = new Set<(bank: string) => void>();

/* Forget a bank's list (a save, Add to bank, or an assistant's move changed it): a page showing
   it reads it again now, keeping the old one on screen meanwhile; the next page that shows it too.
   Its questions' remembered versions go with it: one of them may have just changed. */
export function forgetBankListing(bank: string): void {
  listings.delete(bank);
  forgetVersionsOf(bank);
  listeners.forEach((told) => told(bank));
}

/*
 * Each question's versions as last read in this run, by bank and path: the question's page shows
 * them while it reads them again, so a question opened before shows at once (2026-11-10). Only a
 * stand-in: the page always reads them again and moves to what it reads. Forgotten with the bank's
 * list (every change this app makes to a bank forgets that) and by "Read the bank again"; a change
 * made elsewhere (a colleague's push) shows when the read answers, within a second or two.
 */
const versionsRead = new Map<string, Version[]>();
const versionsKey = (bank: string, path: string) => `${bank}|${path}`;
export function rememberVersions(bank: string, path: string, list: Version[]): void {
  if (versionsRead.size > 2000) versionsRead.clear();   // a whole bank got ready ahead fits (preview/readyQueue.ts); never a store
  versionsRead.set(versionsKey(bank, path), list);
}
export function recallVersions(bank: string, path: string): Version[] | null {
  return versionsRead.get(versionsKey(bank, path)) ?? null;
}
function forgetVersionsOf(bank: string): void {
  for (const key of [...versionsRead.keys()]) if (key.startsWith(`${bank}|`)) versionsRead.delete(key);
}

export interface BankQuestions {
  /* The list on screen: the latest read, else the one remembered from before. */
  listing: Listing | null;
  /* The read failed and there is no list to show. */
  error: ApiError | null;
  /* Nothing to show yet: the first read is out. */
  loading: boolean;
  /* A read is out while a list is on screen (it stays until the answer comes). */
  refreshing: boolean;
  /* The read failed but an older list is on screen. */
  refreshFailed: ApiError | null;
  /* Read the bank again (the refresh button): the server forgets it too. */
  reread: () => void;
  /* Try a failed read again. */
  retry: () => void;
}

export function useBankQuestions(bank: string): BankQuestions {
  const [state, setState] = useState<{ for: string | null; error: ApiError | null; asking: boolean }>({ for: null, error: null, asking: true });
  const [round, setRound] = useState(0);
  useEffect(() => {
    let live = true;
    setState((s) => (s.for === bank && s.asking && !s.error ? s : { for: bank, error: null, asking: true }));
    listing(bank).then(
      () => { if (live) setState({ for: bank, error: null, asking: false }); },
      (e) => { if (live) setState({ for: bank, error: e instanceof ApiError ? e : new ApiError(0, String(e)), asking: false }); },
    );
    return () => { live = false; };
  }, [bank, round]);
  useEffect(() => {
    const told = (forgotten: string) => { if (forgotten === bank) setRound((r) => r + 1); };
    listeners.add(told);
    return () => { listeners.delete(told); };
  }, [bank]);
  const reread = useCallback(() => {
    listings.delete(bank);
    forgetVersionsOf(bank);
    forgetBankWork(bank); // the In progress and Issues tabs too (Michele, 2026-10-28)
    setState({ for: bank, error: null, asking: true }); // the list on screen stays until the new one comes
    api.refresh(bank).catch(() => undefined).finally(() => setRound((r) => r + 1));
  }, [bank]);
  const retry = useCallback(() => {
    listings.delete(bank);
    setState({ for: bank, error: null, asking: true });
    setRound((r) => r + 1);
  }, [bank]);
  const mine = state.for === bank;
  const shown = recall<Listing>(storedAs(bank))?.data ?? null;
  const error = mine ? state.error : null;
  const asking = !mine || state.asking;
  return {
    listing: shown,
    error: shown ? null : error,
    loading: !shown && !error,
    refreshing: !!shown && asking,
    refreshFailed: shown ? error : null,
    reread,
    retry,
  };
}

/* A question's address: each folder of its path kept readable, as its own segment. */
/* The bank in the address (/banks/<name>/...), for what sits outside the pages' routes (the top bar, the chat panel). */
export function bankInAddress(pathname: string): string | null {
  const m = /^\/banks\/([^/]+)/.exec(pathname);
  return m ? decodeURIComponent(m[1]) : null;
}

/* A version as the chat's "Sees:" line and the agent's note name it: "v3 (the latest)", "the draft". */
export function versionWords(v: { number: number; latest: boolean; draft: boolean } | null | undefined): string | undefined {
  if (!v) return undefined;
  if (v.draft) return "the draft (not in the bank yet)";
  return `v${v.number}${v.latest ? " (the latest)" : ""}`;
}

/* The addresses below come from the page list (shell/pages.json, through hrefFor), so a page that
   moves moves here too. */

/* A question's page; `version`: an older version to show (Moodle's number). */
export function questionHref(bank: string, path: string, version?: number): string {
  return hrefFor("question", { bank, path }, { v: version || undefined });
}

/* A question's page showing its open draft (not in the bank yet): its plan and its preview. */
export function draftHref(bank: string, path: string): string {
  return hrefFor("question", { bank, path }, { v: "draft" });
}

/* The editor's address for a question; `version` is the version opened (Moodle's number). */
export function editHref(bank: string, path: string, version?: number): string {
  return hrefFor("editor", { bank, path }, { v: version || undefined });
}

/* The plan editor's address for a question; `branch`: its draft (none: the question's one draft, else main). */
export function planHref(bank: string, path: string, branch?: string | null): string {
  return hrefFor("plan", { bank, path }, { branch: branch || undefined });
}

/* The name a question shows when its XML has none: its file's name. */
/* A question's file name without its folder or .xml ("difference_of_two_squares"): to tell two of the same name apart. */
export function fileStem(path: string): string {
  return (path.split("/").pop() ?? path).replace(/\.xml$/i, "");
}

/*
 * A question's name while it has no other: its file in words ("difference_of_two_squares.xml" ->
 * "Difference of two squares"), never the file name itself (docs/ui_restructure.md 2.6; the walk
 * round of 2026-10-30: a draft's plan page was titled in snake_case). The chat's nameFromPath and
 * To do's nameFromFile say it the same way.
 */
export function fallbackTitle(path: string): string {
  const words = fileStem(path).replace(/[_-]+/g, " ").trim();
  return words ? words.charAt(0).toUpperCase() + words.slice(1) : "New question";
}

export const NO_CATEGORY = "(no category)";
export const categoryOf = (q: QuestionItem) => q.category || NO_CATEGORY;

/* "2026-09-30T10:12:00+02:00" -> "30 Sep 2026" (the list's Changed column, the version menu). */
export function shortDate(iso: string | undefined): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(0, 10);
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

export const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/*
 * The banks, read once and shared by the bar and the home page, and read again after
 * forgetBanks(). WHY (found 2026-10-08, the first installed run): the home page read the
 * list (empty) before sending the person to the first run, where they added a bank; back
 * home, the bar and the page still showed the empty list until the app was reopened.
 */
let banksOnce: Promise<Bank[]> | null = null;
const banksListeners = new Set<() => void>();

function loadBanks(): Promise<Bank[]> {
  if (!banksOnce) {
    banksOnce = api.banks().then((r) => r.banks);
    banksOnce.catch(() => { banksOnce = null; });
  }
  return banksOnce;
}

/* The banks changed (one added, removed, or made the default): read them again and tell every page showing them. */
export function forgetBanks(): void {
  banksOnce = null;
  banksListeners.forEach((l) => l());
}

export function useBanks(): { banks: Bank[] | null; error: Error | null } {
  const [state, setState] = useState<{ banks: Bank[] | null; error: Error | null }>({ banks: null, error: null });
  const [round, setRound] = useState(0);
  useEffect(() => {
    const again = () => setRound((r) => r + 1);
    banksListeners.add(again);
    return () => { banksListeners.delete(again); };
  }, []);
  useEffect(() => {
    let live = true;
    loadBanks().then(
      (banks) => { if (live) setState({ banks, error: null }); },
      (error) => { if (live) setState({ banks: null, error }); },
    );
    return () => { live = false; };
  }, [round]);
  return state;
}

