/*
 * The app's map, read from pages.json (docs/ui_restructure.md section 6): every page's
 * address, its place in the top bar, its name, its parent; the places; each area's tabs;
 * the roads; the redirects. Everything that needs a page's address or name asks here, so
 * a page's address and name are written once (before, they were written in five to eight
 * files that drifted apart: the back link from a new quiz said "New question").
 *
 * Who reads it: App.tsx (one route per address), the top bar and the area tabs
 * (AppShell.tsx, AreaTabs.tsx), the back links (backTrail.ts), the assistants' page
 * addresses (agentNavigation.ts), useScreen (the "Sees:" line hears the bar's words),
 * the ? map (Overview.tsx), the road (components/ui.tsx), and tests/test_page_registry.py.
 *
 * LAYERS (issue #27): every field is "fixed" (code and tests rely on it: an id, an address)
 * or "layerable" (words and arrangement: a name, a place, an order). A person's copy (an
 * overlay, by id) may one day change only the layerable ones; withOverlay below refuses the
 * rest. No overlay ships now: the default is bundled here, because the routes need it at once.
 *
 * In a development build, a page id or a missing address part that the list doesn't know
 * stops with an error (devStop), so a slip TypeScript can't see shows the first time the
 * page opens (the browser test runs the development build). A built app only warns.
 */
import { useSyncExternalStore } from "react";
import data from "./pages.json";

// --- The shapes ---------------------------------------------------------------------------

export type Level = "basic" | "expert" | "unlisted";

export interface PageEntry {
  id: string;
  /* Its address, in React Router's form: ":bank" a part, "*" the rest (a question's path). */
  path: string;
  /* Other addresses that open the same view ("/settings" for "/settings/:section"). */
  also?: string[];
  /* Only when the address carries these (?agent=documentation: Reference pages, not Instructions). */
  query?: Record<string, string>;
  /* Its place in the top bar (a place's id), or null for a page outside the map (Setup, Design). */
  place: string | null;
  level: Level;
  /* Its name: the back link, the "Sees:" line, the tabs. "{number}" is filled from its address. */
  label: string;
  /* The page above it, for a back link when there is no page you came from. */
  parent: string | null;
  /* What the page tells the chat it is (api.ts ScreenPage): agents/app_service.py words it. */
  screen: string;
  /* What the assistants call it (agents/show_page_tool.py's PAGES), when they can open it. */
  agent?: string;
  /* The road its question takes (roads below), on a page that makes a question. */
  road?: string;
  /* Its next steps' file (next/<next>.json), when not next/<id>.json; false: an expert page with no ending. */
  next?: string | false;
  /* Every address of it is one page for the back link (Settings' sections). */
  one_page?: boolean;
  description?: string;
}

export interface PlaceEntry {
  id: string;
  label: string;
  order: number;
  /* "work": your work (Questions, In progress, Issues); "how": how the app works (Pipeline, Settings). */
  side: "work" | "how";
  /* The page the place opens. */
  home: string;
  description: string;
  /* A place named after the bank's destination ("Book" for a PreTeXt bank, later); none uses it since the Moodle place went (2026-11-09). */
  destinations?: Record<string, string>;
}

export interface AreaEntry {
  id: string;
  label: string;
  place: string;
  /* Its pages, shown as tabs (AreaTabs.tsx), in this order. */
  tabs: string[];
}

export interface RoadStep { id: string; label: string }

/* A person's copy of the map, by id: only layerable fields (none ships now). */
export interface Overlay {
  pages?: Record<string, Partial<PageEntry>>;
  places?: Record<string, Partial<PlaceEntry>>;
  areas?: Record<string, Partial<AreaEntry>>;
}

export type Params = Record<string, string | number | undefined | null>;
export type Query = Record<string, string | number | boolean | undefined | null>;

// --- Development checks ---------------------------------------------------------------------

/* A slip the lists can't account for: an error in development, a warning in a built app. */
export function devStop(message: string): void {
  if (import.meta.env.DEV) throw new Error(`Page list: ${message}`);
  console.warn(`Page list: ${message}`);
}

// --- The overlay: only layerable fields change ------------------------------------------------

function layerableOf(kind: keyof typeof data.schema): string[] {
  return (data.schema[kind] as { layerable: string[] }).layerable;
}

/* `items` with `changes` (by id) laid over them; a change to a fixed field is refused. */
export function withOverlay<T extends { id: string }>(items: T[], changes: Record<string, Partial<T>> | undefined,
  kind: "page" | "place" | "area"): T[] {
  if (!changes) return items;
  const layerable = layerableOf(kind);
  return items.map((item) => {
    const change = changes[item.id];
    if (!change) return item;
    const refused = Object.keys(change).filter((key) => !layerable.includes(key));
    if (refused.length) devStop(`a copy can't change the ${kind} "${item.id}"'s ${refused.join(", ")} (fixed)`);
    const allowed = Object.fromEntries(Object.entries(change).filter(([key]) => layerable.includes(key)));
    return { ...item, ...allowed };
  });
}

const OVERLAY: Overlay = {}; // a person's copy, later (definitions/app/, issue #27)

export const PAGES: PageEntry[] = withOverlay(data.pages as unknown as PageEntry[], OVERLAY.pages, "page");
export const PLACES: PlaceEntry[] = withOverlay(data.places as unknown as PlaceEntry[], OVERLAY.places, "place")
  .slice().sort((a, b) => a.order - b.order);
export const AREAS: AreaEntry[] = withOverlay(data.areas as AreaEntry[], OVERLAY.areas, "area");
export const ROADS = data.roads as Record<string, RoadStep[]>;
export const ROAD_ENDS = data.road_ends as Record<string, string>;
export const REDIRECTS = data.redirects as { from: string; to: string }[];
/* The words of the ? map (Overview.tsx) and Setup's Ready step. */
export const MAP_WORDS = data.map;
export type RoadMade = keyof typeof data.roads;

const byId = new Map(PAGES.map((p) => [p.id, p]));

/* A page by its id; an id the list doesn't have stops in development. */
export function pageById(id: string): PageEntry {
  const found = byId.get(id);
  if (!found) {
    devStop(`no page "${id}"`);
    return { id, path: "/", place: null, level: "unlisted", label: "Back", parent: null, screen: "other" };
  }
  return found;
}

export function placeById(id: string | null | undefined): PlaceEntry | null {
  return PLACES.find((p) => p.id === id) ?? null;
}

/* A place's name in the bar: its own, or the bank's destination's where the place has one. */
export function placeLabel(place: PlaceEntry, destination?: string | null): string {
  return (destination && place.destinations?.[destination]) || place.label;
}

/* The area whose tabs include this page (the Pipeline), or null. */
export function areaOf(pageId: string): AreaEntry | null {
  return AREAS.find((a) => a.tabs.includes(pageId)) ?? null;
}

/* A name with its {parts} filled from the address ("Issue #{number}" -> "Issue #12"). */
export function fillName(label: string, params: Params): string {
  return label.replace(/\{(\w+)\}/g, (_, key: string) => String(params[key] ?? ""));
}

// --- From an address to a page ---------------------------------------------------------------

interface Pattern { page: PageEntry; regex: RegExp; names: string[]; score: number }

function escapeRegex(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function compile(page: PageEntry, path: string): Pattern {
  const names: string[] = [];
  const segments = path.split("/").filter(Boolean);
  let statics = 0;
  let wild = false;
  const parts = segments.map((seg) => {
    if (seg === "*") { names.push("path"); wild = true; return "(.+)"; }
    if (seg.startsWith(":")) { names.push(seg.slice(1)); return "([^/]+)"; }
    statics += 1;
    return escapeRegex(seg);
  });
  const regex = new RegExp(`^/${parts.join("/")}/?$`);
  // Most specific first: an address that needs a query, then more fixed parts, a "*" last.
  const score = (page.query ? 1000 : 0) + statics * 10 - (wild ? 5 : 0);
  return { page, regex, names, score };
}

const PATTERNS: Pattern[] = PAGES.flatMap((page) => [page.path, ...(page.also ?? [])].map((path) => compile(page, path)))
  .sort((a, b) => b.score - a.score);

function decode(part: string): string {
  try { return decodeURIComponent(part); } catch { return part; }
}

/* The page at an address, and the parts of its address ("path" for the "*"); null for none. */
export function pageAt(pathname: string, search = ""): { page: PageEntry; params: Record<string, string> } | null {
  const path = pathname || "/";
  const query = new URLSearchParams(search);
  for (const pattern of PATTERNS) {
    const match = pattern.regex.exec(path);
    if (!match) continue;
    if (pattern.page.query && !Object.entries(pattern.page.query).every(([k, v]) => query.get(k) === v)) continue;
    const params: Record<string, string> = {};
    pattern.names.forEach((name, i) => {
      const raw = match[i + 1] ?? "";
      params[name] = name === "path" ? raw.split("/").map(decode).join("/") : decode(raw);
    });
    return { page: pattern.page, params };
  }
  return null;
}

function splitAddress(address: string): [string, string] {
  const noHash = address.split("#")[0];
  const at = noHash.indexOf("?");
  return at < 0 ? [noHash, ""] : [noHash.slice(0, at), noHash.slice(at)];
}

/*
 * What a page called itself, by its path: a question's page gives its name, so a way back to it
 * says "Sum of two integers", not "Question" (docs/ui_restructure.md 4.1: it names the real page;
 * the walk round of 2026-10-30). Kept while the app runs.
 */
const pageNames = new Map<string, string>();
export function nameThisAddress(pathname: string, name: string): void {
  if (name) pageNames.set(pathname, name);
}

/* A page's name from its address, for a back link ("Issues", "Batch for issue #12", a question's own name); "Back" for none. */
export function labelFor(address: string): string {
  const [pathname, search] = splitAddress(address);
  const named = pageNames.get(pathname);
  if (named) return named;
  const at = pageAt(pathname, search);
  return at ? fillName(at.page.label, at.params) : "Back";
}

// --- From a page to an address ----------------------------------------------------------------

/*
 * A page's address, its parts filled in (each one encoded; a question's path keeps its
 * folders readable) and `query` added after the page's own (?agent=documentation&page=...).
 * A part the address needs and `params` lacks stops in development.
 */
export function hrefFor(id: string, params: Params = {}, query: Query = {}): string {
  const page = pageById(id);
  const missing: string[] = [];
  const filled = page.path.split("/").map((seg) => {
    if (seg === "*") {
      const value = params.path;
      if (value == null || value === "") missing.push("path");
      return String(value ?? "").split("/").map(encodeURIComponent).join("/");
    }
    if (seg.startsWith(":")) {
      const value = params[seg.slice(1)];
      if (value == null || value === "") missing.push(seg.slice(1));
      return encodeURIComponent(String(value ?? ""));
    }
    return seg;
  }).join("/") || "/";
  if (missing.length) devStop(`the address of "${id}" needs ${missing.join(", ")}`);
  const pairs: string[] = [];
  for (const [key, value] of Object.entries({ ...(page.query ?? {}), ...query })) {
    if (value === undefined || value === null || value === "" || value === false) continue;
    pairs.push(`${encodeURIComponent(key)}=${encodeURIComponent(String(value))}`);
  }
  return pairs.length ? `${filled}?${pairs.join("&")}` : filled;
}

/* Whether `params` hold every part the page's address needs (so hrefFor can build it). */
export function canHref(id: string, params: Params): boolean {
  const page = byId.get(id);
  if (!page) return false;
  return page.path.split("/").every((seg) => {
    const name = seg === "*" ? "path" : seg.startsWith(":") ? seg.slice(1) : null;
    return name === null || (params[name] != null && params[name] !== "");
  });
}

/* Whether a page's address needs a bank. */
export function needsBank(id: string): boolean {
  return pageById(id).path.includes(":bank");
}

/* The address a place opens, in `bank` (null when it needs a bank and there is none). */
export function navFor(placeId: string, bank: string | null): string | null {
  const place = placeById(placeId);
  if (!place) { devStop(`no place "${placeId}"`); return null; }
  const home = pageById(place.home);
  if (home.path.includes(":bank")) return bank ? hrefFor(home.id, { bank }) : null;
  // A home with a part of its own to choose (Settings' section): its plain address opens the first.
  const plain = /[:*]/.test(home.path) ? home.also?.find((a) => !/[:*]/.test(a)) : home.path;
  return plain ?? null;
}

/*
 * Where the bank switcher goes, to stay in the same place (Issues in one bank -> Issues in
 * the other): the same page when it is a place's own page or an area's tab, else the place's
 * own page. null: the page is outside a bank (Pipeline, Settings), so the address stays.
 */
export function addressInBank(pathname: string, search: string, bank: string): string | null {
  const at = pageAt(pathname, search);
  if (!at || !at.page.path.includes(":bank")) return null;
  const place = placeById(at.page.place);
  const keep = !!areaOf(at.page.id) || place?.home === at.page.id;
  const id = keep ? at.page.id : place && needsBank(place.home) ? place.home : "questions";
  return hrefFor(id, { bank });
}

/* The bank the address is in, from the page list's ":bank" (null outside a bank). */
export function bankOf(pathname: string): string | null {
  return pageAt(pathname)?.params.bank ?? null;
}

// --- The last bank you opened -------------------------------------------------------------------
// Outside a bank (Pipeline, Settings) the bar's places and + New question use it, and "/" opens it.

const LAST_BANK = "last-bank";
const bankListeners = new Set<() => void>();
let remembered: string | null = readRemembered();

function readRemembered(): string | null {
  try { return localStorage.getItem(LAST_BANK); } catch { return null; }
}

/* A bank page was opened: it becomes the last bank. */
export function rememberBank(name: string): void {
  if (!name || name === remembered) return;
  remembered = name;
  try { localStorage.setItem(LAST_BANK, name); } catch { /* storage blocked: remembered for this page load */ }
  bankListeners.forEach((told) => told());
}

/* The last bank opened, when it is still one of `banks`; else the first of them (null: no bank). */
export function lastBank(banks?: { name: string }[] | null): string | null {
  if (!banks) return remembered;
  if (remembered && banks.some((b) => b.name === remembered)) return remembered;
  return banks[0]?.name ?? null;
}

function subscribeBank(told: () => void) {
  bankListeners.add(told);
  return () => { bankListeners.delete(told); };
}

/* lastBank, kept up to date on screen. */
export function useLastBank(banks?: { name: string }[] | null): string | null {
  useSyncExternalStore(subscribeBank, () => remembered);
  return lastBank(banks);
}
