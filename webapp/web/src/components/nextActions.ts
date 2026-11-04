/*
 * The next steps as data (docs/ui_restructure.md section 4): the closed list of verbs
 * (next/actions.json) and each page's states (next/<page>.json, found here by
 * import.meta.glob, so a slice adding its page's file touches no other file).
 * components/NextSteps.tsx draws them; a page may also read a state's words here
 * (nextState) or a verb's name (verbLabel) where it draws a button of its own.
 *
 * In a development build, a page file, a state or a verb the lists don't have stops with an
 * error the first time it is asked for (devStop), so a slip shows the first time the page opens.
 */
import actions from "../next/actions.json";
import { devStop, type Params, type Query } from "../shell/pages";

export interface Verb {
  label: string;
  icon?: string;
  /* A link to this page of the list (shell/pages.json), with these parts and query added. */
  to?: string;
  params?: Params;
  query?: Query;
  /* "back": to the page you came from; "external": a link out of the app (the page gives it). */
  kind?: "back" | "external";
}

export interface NextState {
  /* true: something just ended, so a Next bar; false: the steps sit in the page head. */
  ends: boolean;
  /* A Next bar's first words, when not "Done." (a stop, an error: the walk round of 2026-10-30
     found every ending, a crash too, opening with a green tick and "Done."), and its tone:
     done (the green tick, the default), neutral (stopped, discarded, ended) or error. */
  lead?: string;
  tone?: "done" | "neutral" | "error";
  say?: string;
  primary?: string;
  actions?: string[];
}

export const VERBS = actions.verbs as Record<string, Verb>;
/* The Next bar's first word ("Done."). */
export const NEXT_BAR_LEAD: string = actions.next_bar_lead;

const found = import.meta.glob("../next/*.json", { eager: true, import: "default" }) as Record<string, Record<string, unknown>>;

/* Every page's states, by its file's name ("conversation" for next/conversation.json); notes (_...) left out. */
export const NEXT_FILES: Record<string, Record<string, NextState>> = Object.fromEntries(
  Object.entries(found)
    .map(([file, states]) => [file.replace(/^.*\/([^/]+)\.json$/, "$1"), states] as const)
    .filter(([name]) => name !== "actions")
    .map(([name, states]) => [name, Object.fromEntries(Object.entries(states).filter(([key]) => !key.startsWith("_"))) as Record<string, NextState>]),
);

/* A page's state; one the lists don't have stops in development (null in a built app). */
export function nextState(page: string, state: string): NextState | null {
  const states = NEXT_FILES[page];
  if (!states) { devStop(`no next/${page}.json`); return null; }
  const found = states[state];
  if (!found) { devStop(`next/${page}.json has no state "${state}"`); return null; }
  return found;
}

/* A verb; one not in next/actions.json stops in development. */
export function verbOf(id: string): Verb | null {
  const verb = VERBS[id];
  if (!verb) { devStop(`"${id}" isn't a verb of next/actions.json`); return null; }
  return verb;
}

/* Words with their {parts} filled ("“{name}” is in your bank."); a part not given stays empty. */
export function fillWords(text: string, vars: Record<string, string | number | undefined> = {}): string {
  return text.replace(/\{(\w+)\}/g, (_, key: string) => String(vars[key] ?? ""));
}

/* A verb's name on a button, its parts filled. */
export function verbLabel(id: string, vars: Record<string, string | number | undefined> = {}): string {
  const verb = verbOf(id);
  return verb ? fillWords(verb.label, vars) : id;
}
