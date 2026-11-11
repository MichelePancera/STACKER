/*
 * Questions got ready before they are opened (Michele, 2026-11-11: "For the idle: yes. with
 * priority to current category (even if not on that page)").
 *
 * WHY. A first open waited ~1.1 s even when the server had already rendered the question: 0.3 s
 * for its versions, 0.5 s to open it, the rest MathJax typesetting it. Here, while the pages wait
 * on nothing else (api.ts's pagesAreWaiting), the shell asks the server for a few questions at a
 * time (api.ready: their versions, prepared preview and first variant's render) and keeps them
 * where the question's page looks first (bankData.ts's rememberVersions, previewMemory.ts). Opening
 * one then waits on no request: the page still opens it on the server, in the background.
 *
 * WHICH FIRST. The current category: the one of the question on screen, else the one last opened
 * in the list, whichever page is showing (putFirst). Then, only when STACK runs on this machine,
 * the rest of the bank in the list's order; a shared STACK server (IDEMS's, Edinburgh's) is asked
 * only for the current category, as the category preload of 2026-10-08 asked it. At most
 * READY_AT_MOST questions, below what the page keeps (KEPT_RENDERS_IN_PAGE).
 *
 * HOW MUCH AT ONCE. One request at a time, AT_ONCE questions in it, and the server asks STACK one
 * at a time (webapp/server/preview.py's make_ready). When STACK isn't answering, a pause. A
 * question the server leaves out (it can't be previewed) isn't asked again in this run: opening it
 * says why. A question whose remembered versions were forgotten (a save, Read the bank again:
 * bankData.ts) is asked again when the bank's list comes back.
 */
import { useEffect } from "react";
import { api, pagesAreWaiting, type QuestionItem, type ReadyQuestion } from "../api";
import { categoryOf, recallVersions, rememberVersions, useBankQuestions } from "../bankData";
import { keepFirstRender, KEPT_RENDERS_IN_PAGE, openedBefore, preferredPreviewLanguage, rememberOpened, versionIdOf } from "./previewMemory";

const AT_ONCE = 3;
export const READY_AT_MOST = Math.floor(KEPT_RENDERS_IN_PAGE * 0.8);
const QUIET_MS = 300;            // the pages have waited on nothing for this long: their turn is over
const PAUSE_MS = 120_000;        // after STACK or the server didn't answer

let bank = "";
let questions: QuestionItem[] = [];
const firstOf = new Map<string, string>();     // bank -> its current category
let stackLocal: boolean | null = null;         // asked once; again when Settings switches the STACK server
const leftOut = new Set<string>();             // `${bank}|${path}` the server couldn't get ready
let running = false;
let pausedUntil = 0;

/* The shell's part, on every page: the bank the pages are on, and its list each time it is read. Draws nothing. */
export function GetReady({ bank: name }: { bank: string }): null {
  const { listing } = useBankQuestions(name);
  useEffect(() => { readyBank(name, listing?.questions ?? null); }, [name, listing]);
  return null;
}

/* The bank the pages are on, and its questions as the list reads them. */
function readyBank(name: string, items: QuestionItem[] | null): void {
  bank = name;
  questions = items ?? [];
  kick();
}

/* The current category of a bank: the question on screen's, or the one just opened in the list. */
export function putFirst(name: string, category: string): void {
  if (firstOf.get(name) === category) return;
  firstOf.set(name, category);
  kick();
}

/* Settings switched the STACK server: whether it runs on this machine is asked again. */
export function stackServerChanged(): void {
  stackLocal = null;
  pausedUntil = 0;
  kick();
}

function kick(): void { void work(); }

/* Ready when the page would show it at once: its versions are remembered, and the version it opens first is prepared. */
function isReady(name: string, path: string): boolean {
  const latest = recallVersions(name, path)?.find((v) => v.latest);
  return !!latest && !!openedBefore(versionIdOf(name, path, latest.commit));
}

/* The next few to ask for: the current category first, then (STACK on this machine) the rest. */
function nextPaths(): string[] {
  const first = firstOf.get(bank);
  const inFirst = first === undefined ? [] : questions.filter((q) => categoryOf(q) === first);
  const rest = stackLocal ? questions.filter((q) => first === undefined || categoryOf(q) !== first) : [];
  const out: string[] = [];
  for (const q of [...inFirst, ...rest].slice(0, READY_AT_MOST)) {
    if (leftOut.has(`${bank}|${q.path}`) || isReady(bank, q.path)) continue;
    out.push(q.path);
    if (out.length === AT_ONCE) break;
  }
  return out;
}

/* Resolves once the pages have waited on nothing for QUIET_MS. */
function quiet(): Promise<void> {
  return new Promise((done) => {
    let since = 0;
    const timer = window.setInterval(() => {
      if (pagesAreWaiting()) since = 0;
      else if (!since) since = Date.now();
      else if (Date.now() - since >= QUIET_MS) { window.clearInterval(timer); done(); }
    }, 100);
  });
}

function pause(): void {
  pausedUntil = Date.now() + PAUSE_MS;
  window.setTimeout(kick, PAUSE_MS + 50);
}

function keep(forBank: string, path: string, q: ReadyQuestion): void {
  rememberVersions(forBank, path, q.versions);
  const id = versionIdOf(forBank, path, q.commit);
  if (!openedBefore(id)) rememberOpened(id, q.prepared);
  keepFirstRender(q.prepared.preview_id, q.render);
}

async function work(): Promise<void> {
  if (running) return;
  running = true;
  try {
    while (bank && Date.now() >= pausedUntil) {
      const forBank = bank;
      if (stackLocal === null) {
        await quiet();
        stackLocal = (await api.ready(forBank, [], null)).stack_local;
        continue;
      }
      const paths = nextPaths();
      if (!paths.length) return;
      await quiet();
      if (forBank !== bank) continue;   // the pages moved to another bank meanwhile
      const answer = await api.ready(forBank, paths, preferredPreviewLanguage());
      stackLocal = answer.stack_local;
      for (const path of paths) {
        const q = answer.questions[path];
        if (q) keep(forBank, path, q);
        else if (!answer.stack_failed) leftOut.add(`${forBank}|${path}`);
      }
      if (answer.stack_failed) { pause(); return; }
    }
  } catch {
    pause();   // the server isn't answering: the pages say so; this tries again later
  } finally {
    running = false;
  }
}
