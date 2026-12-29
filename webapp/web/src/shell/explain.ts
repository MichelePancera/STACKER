/*
 * What a control is and does, in one line, for whoever rests the pointer on it (Michele, 2026-12-29: "on everything
 * there is in the app, above all what can be clicked or where one edits, a small explanation should appear").
 *
 * Kept in one place, shell/control_hints.json, by the name the control has on screen, so no page carries its own and
 * one act is explained in the same words everywhere. A name may hold * ("Add all * to bank"). In order:
 *   1. its own `title`, where a page has something to say about this very moment;
 *   2. `data-explain`, for a control whose words are somebody's content (a question's name): the key to look up;
 *   3. the page's own section of the file ("editor"), then "everywhere", then the words of hints.json;
 *   4. an assistant's name: the role its agent.json gives;
 *   5. a link with none of these: what the page it goes to is for ("links", by the page's id).
 * A name longer than a line says it already, and so does an icon's of three words or more: the icon shows its name.
 * The browser test asks `window.__explained()` on every page it opens and fails on a control with none of them.
 */
import { api } from "../api";
import explained from "./control_hints.json";
import words from "./hints.json";
import { pageAt } from "./pages";

const CONTROLS = "button, a[href], input, select, textarea, summary, [role=button], [role=tab], [role=radio], [role=menuitem], [role=slider], [role=separator][tabindex], [contenteditable=true]";
type Section = { exact: Map<string, string>; like: [RegExp, string][] };

const plain = (text: string) => text.replace(/\s+/g, " ").trim().toLowerCase();

function section(of: Record<string, string>): Section {
  const exact = new Map<string, string>(), like: [RegExp, string][] = [];
  for (const [name, says] of Object.entries(of)) {
    if (name.includes("*")) like.push([new RegExp(`^${plain(name).replace(/[.+?^${}()|[\]\\]/g, "\\$&").replace(/\*/g, ".*")}$`), says]);
    else exact.set(plain(name), says);
  }
  like.sort((a, b) => b[0].source.length - a[0].source.length);   // the one that says most of the name wins
  return { exact, like };
}

const { links, _about: _, ...byPage } = explained as unknown as { links: Record<string, string>; _about: string } & Record<string, Record<string, string>>;
const SECTIONS = new Map(Object.entries(byPage).map(([id, of]) => [id, section(of)]));
const WORDS = section(Object.fromEntries(Object.entries(words).filter(([w]) => !w.startsWith("_"))));
const from = (s: Section | undefined, name: string) => s?.exact.get(name) ?? s?.like.find(([is]) => is.test(name))?.[1];

/* The assistants' names and roles, read once; until then (or if the read fails) nothing is said of them. */
let assistants: Map<string, string> | null = null;
export function readAssistants() {
  if (assistants) return;
  assistants = new Map();
  api.agents().then((r) => {
    for (const a of r.agents) if (a.role) assistants!.set(a.name.toLowerCase(), `${a.name}: ${a.role}.`);
  }, () => undefined);
}
export const roleOf = (name: string) => assistants?.get(plain(name));

const LONG = 70;   // a name this long is a sentence: it says what it does
const onScreen = (control: HTMLElement) => !!control.textContent?.trim() || control.matches("input, select, textarea");

/* The control under the pointer: a label stands for its box. */
export function controlAt(target: EventTarget | null): HTMLElement | null {
  if (!(target instanceof Element) || target.closest(".word-hint")) return null;
  const found = target.closest<HTMLElement>(CONTROLS);
  if (found) return found;
  const label = target.closest("label");
  return label ? (label.control ?? label.querySelector<HTMLElement>(CONTROLS)) : null;
}

/* Its name, as a screen reader says it: near enough for the names the app gives. */
export function nameOf(control: HTMLElement): string {
  const by = control.getAttribute("aria-labelledby");
  const said = control.getAttribute("aria-label") || (by && by.split(" ").map((id) => document.getElementById(id)?.textContent ?? "").join(" "));
  if (said) return said.trim();
  const labels = (control as HTMLInputElement).labels;
  if (labels?.length) {
    const own = labels[0].cloneNode(true) as HTMLElement;
    own.querySelectorAll("input, select, textarea, button, .btn-reason").forEach((e) => e.remove());
    return (own.textContent ?? "").replace(/\s+/g, " ").trim();
  }
  if (control.matches("input, select, textarea")) return control.getAttribute("placeholder") ?? "";
  return (control.textContent ?? "").replace(/\s+/g, " ").trim();
}

export function explanationOf(control: HTMLElement): string {
  const name = nameOf(control);
  const title = control.closest<HTMLElement>("[title], [data-title]");
  const own = title && (title === control || title.contains(control)) ? title.title || title.dataset.title || "" : "";
  if (own && plain(own) !== plain(name)) return own;
  const key = plain(control.closest<HTMLElement>("[data-explain]")?.dataset.explain ?? name);
  const here = pageAt(window.location.pathname, window.location.search)?.page.id ?? "";
  const says = from(SECTIONS.get(here), key) ?? roleOf(key) ?? from(SECTIONS.get("everywhere"), key) ?? from(WORDS, key);
  if (says) return onScreen(control) ? says : `${name}. ${says}`;   // an icon alone has no word on screen
  if (control instanceof HTMLAnchorElement && control.origin === window.location.origin) {
    const to = pageAt(control.pathname, control.search)?.page.id;
    if (to && links[to]) return links[to];
  }
  return !onScreen(control) && name.split(" ").length > 2 ? name : "";
}

/* The controls on screen as "page | kind | name | what is said of it", for the browser test and for whoever reads the lines over:
   nothing after the last bar is a control with no line. */
if (import.meta.env.DEV) {
  (window as unknown as { __explained: () => string[] }).__explained = () => {
    const here = pageAt(window.location.pathname, window.location.search)?.page.id ?? "?";
    return [...new Set([...document.querySelectorAll<HTMLElement>(CONTROLS)]
      .filter((c) => c.offsetParent !== null && !["hidden", "file"].includes((c as HTMLInputElement).type))
      .map((c) => `${here} | ${c.tagName.toLowerCase()} | ${nameOf(c).slice(0, 90)} | ${nameOf(c).length > LONG ? "(it says it)" : explanationOf(c)}`.replace(/\s+/g, " ")))];
  };
}
