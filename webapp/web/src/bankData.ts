/*
 * A bank's question list, read once and shared by the list and the question pages
 * (going from one to the other doesn't read the bank again). The server itself
 * downloads each bank once and then reads it locally (agents/app_service.py's
 * BankBrowser); "Read the bank again" forgets both, and the bank's issues and drafts
 * (work/workData.ts) with them.
 */
import { useCallback, useEffect, useState } from "react";
import { api, ApiError, type Bank, type QuestionItem } from "./api";
import { hrefFor } from "./shell/pages";
import { forgetBankWork } from "./work/workData";

interface Listing {
  questions: QuestionItem[];
  readAt: number; // when the list was read, for "read 2 min ago"
}

const listings = new Map<string, Promise<Listing>>();

function listing(bank: string): Promise<Listing> {
  let found = listings.get(bank);
  if (!found) {
    found = api.questions(bank).then((r) => ({ questions: r.questions, readAt: Date.now() }));
    found.catch(() => listings.delete(bank));
    listings.set(bank, found);
  }
  return found;
}

/* The lists on screen, told when their bank's is forgotten. */
const listeners = new Set<(bank: string) => void>();

/* Forget a bank's list (a save, Add to bank, or an assistant's move changed it): a page showing
   it reads it again now, keeping the old one on screen meanwhile; the next page that shows it too. */
export function forgetBankListing(bank: string): void {
  listings.delete(bank);
  listeners.forEach((told) => told(bank));
}

export interface BankQuestions {
  listing: Listing | null;
  error: ApiError | null;
  loading: boolean;
  /* Read the bank again (the refresh button): the server forgets it too. */
  reread: () => void;
  /* Try a failed read again. */
  retry: () => void;
}

export function useBankQuestions(bank: string): BankQuestions {
  const [state, setState] = useState<{ listing: Listing | null; error: ApiError | null; for: string | null }>({ listing: null, error: null, for: null });
  const [round, setRound] = useState(0);
  useEffect(() => {
    let live = true;
    listing(bank).then(
      (l) => { if (live) setState({ listing: l, error: null, for: bank }); },
      (e) => { if (live) setState({ listing: null, error: e instanceof ApiError ? e : new ApiError(0, String(e)), for: bank }); },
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
    forgetBankWork(bank); // the In progress and Issues tabs too (Michele, 2026-10-28)
    setState({ listing: null, error: null, for: null });
    api.refresh(bank).catch(() => undefined).finally(() => setRound((r) => r + 1));
  }, [bank]);
  const retry = useCallback(() => {
    listings.delete(bank);
    setState({ listing: null, error: null, for: null });
    setRound((r) => r + 1);
  }, [bank]);
  const current = state.for === bank;
  return {
    listing: current ? state.listing : null,
    error: current ? state.error : null,
    loading: !current,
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

