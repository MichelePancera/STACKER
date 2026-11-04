/*
 * Where the back link goes: the page you actually came from (issue #23).
 *
 * Every history entry remembers the last DIFFERENT page shown before it was opened, so
 * moving between Settings sections, between an area's tabs (To do's In progress and Issues;
 * the Pipeline's Pipeline, Instructions, Reference pages and Rules), or changing a page's
 * ?filters, never counts as a page of its own: back from Instructions, reached through the
 * Pipeline tab, goes to the page before the Pipeline, not to the Pipeline tab.
 * Kept by history entry (React Router's `location.key`), so the browser's own Back and
 * Forward, and a reload, keep each entry's "came from"; saved in sessionStorage, which
 * survives a reload of the same tab and nothing more.
 *
 * Back steps through the history to that entry (navigate(-n)) instead of opening it again,
 * so the page comes back as it was left, and the history doesn't grow a loop.
 */
import { useLayoutEffect, useSyncExternalStore } from "react";
import { useLocation, useNavigationType } from "react-router";
import { areaOf, pageAt } from "./pages";

/* A page's name for the back link, from its address: the page list's (shell/pages.json). */
export { labelFor } from "./pages";

export interface CameFrom { path: string; page: string; idx: number | null }
interface Entry { path: string; page: string; idx: number | null; from: CameFrom | null }

const STORE = "back-trail";
const KEEP = 200; // entries kept: plenty for one tab's history

let entries: Record<string, Entry> = load();
let currentKey: string | null = null;
const listeners = new Set<() => void>();

function load(): Record<string, Entry> {
  try { return JSON.parse(sessionStorage.getItem(STORE) ?? "{}") ?? {}; } catch { return {}; }
}

function save() {
  try {
    const keys = Object.keys(entries);
    if (keys.length > KEEP) for (const key of keys.slice(0, keys.length - KEEP)) delete entries[key];
    sessionStorage.setItem(STORE, JSON.stringify(entries));
  } catch { /* private window or blocked storage: the trail lives for this page load only */ }
}

/*
 * Which page an address is, for the back link: the path, except that every address of an
 * area's tabs is one page, and so is every address of a page marked one_page (Settings'
 * sections), both from the page list.
 */
export function pageOf(pathname: string): string {
  const at = pageAt(pathname);
  if (at) {
    const area = areaOf(at.page.id);
    if (area) return `area:${area.id}`;
    if (at.page.one_page) return `page:${at.page.id}`;
  }
  return pathname.replace(/\/+$/, "") || "/";
}

/* Remember where this history entry came from. Called once, high in the app, inside the router. */
export function useRecordBackTrail() {
  const location = useLocation();
  const navigationType = useNavigationType();
  useLayoutEffect(() => {
    const key = location.key;
    const path = location.pathname + location.search;
    // "default" is the key of any entry opened by address, every load of the tab alike: never
    // a remembered one. It has no page inside the app before it, so it is always recorded afresh.
    if (key === "default" || !entries[key] || entries[key].path !== path) {
      const page = pageOf(location.pathname);
      const idx = (window.history.state as { idx?: number } | null)?.idx ?? null;
      const prev = currentKey ? entries[currentKey] : undefined;
      let from: CameFrom | null = null;
      if (prev && navigationType === "REPLACE") from = prev.from; // the same place in the history, a new address
      else if (prev && navigationType === "PUSH") from = prev.page !== page ? { path: prev.path, page: prev.page, idx: prev.idx } : prev.from;
      // POP to an entry never seen (opened by address, or storage cleared): no previous page known.
      entries[key] = { path, page, idx, from };
      save();
    }
    currentKey = key;
    listeners.forEach((listener) => listener());
  }, [location.key, location.pathname, location.search, navigationType]);
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

/* The page this one was opened from, or null when there was none inside the app. */
export function useCameFrom(): CameFrom | null {
  return useSyncExternalStore(subscribe, () => (currentKey ? entries[currentKey]?.from ?? null : null));
}

/* How many steps back in the history `from` is, or null to open it as a new address instead. */
export function stepsBackTo(from: CameFrom): number | null {
  const here = (window.history.state as { idx?: number } | null)?.idx;
  return here != null && from.idx != null && from.idx < here ? from.idx - here : null;
}
