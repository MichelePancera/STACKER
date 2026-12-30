/*
 * What the student preview remembers between pages, while the app runs.
 *
 * Moving between pages without starting over (Michele, 2026-10-08: "once we load a preview
 * for a question and we click edit, we should not have to reload"). The variant and language
 * last shown for a question (by its preview id) are where any preview of it starts again: the
 * editor, Back, opening it again. And the question page hands its prepared preview to the
 * editor (by bank, path and version), which shows it at once instead of waiting for its own
 * build; the server answers its render from memory (webapp/server/preview.py).
 *
 * The preview itself moves too, still loaded (Michele, 2026-10-13: "the preview reloads when I
 * click Edit"): both pages show it through the shell's <Keep id="student-preview">
 * (shell/Keep.tsx), under the same versionKey, so nothing is drawn again.
 */
import type { FirstRender, Prepared, StackReply } from "../api";

/* The language multilingual questions open in (Settings → Language), kept in this window; English otherwise. */
export const PREVIEW_LANGUAGE_KEY = "stack-authoring.preview-language";
export function preferredPreviewLanguage(): string | null {
  try { return localStorage.getItem(PREVIEW_LANGUAGE_KEY); } catch { return null; }
}

export const lastShown = new Map<string, { seed: number; language: string | null }>();

/* What was typed last in a question, by its `typedKey`, with the variant it was typed on: a build going from its first draft to the
   review shows another version, elsewhere on the page, and the answers half typed were gone (tester T31, 2026-12-30). */
export const typedBefore = new Map<string, { seed: number; version: string; answers: Record<string, string> }>();

/* The answers tried at once and their marks, by question: a build's second pass, or the page going to the review, drew the preview again
   and a teacher typed all of them twice (T31, T55, 2026-12-30). `of`: the preview they were marked in. */
export const severalBefore = new Map<string, { text: string; rows: unknown[]; of: string }>();

/* The key a question goes by, whatever its version (the preview's questionKey). */
export function questionPreviewKey(bank: string, path: string): string { return `${bank}|${path}`; }
/* The key a question's version goes by, here and as the preview's versionKey on both pages. */
export function previewKey(bank: string, path: string, version: number | string): string { return `${questionPreviewKey(bank, path)}|${version}`; }
/* Whether a version's key is one of this question's. */
export function isVersionOf(versionKey: string, questionKey: string): boolean { return versionKey.startsWith(`${questionKey}|`); }

const handedOver = new Map<string, Prepared>();
export function handOverPreview(key: string, prepared: Prepared): void { handedOver.set(key, prepared); }
export function handedOverPreview(key: string): Prepared | null { return handedOver.get(key) ?? null; }

/*
 * Going back to a question seen before shows it from here, with no request to wait for (Michele,
 * 2026-11-10: "when I go from a question to another the preview reloads. I think we should
 * memorize"). Each piece kept goes by something that never changes, so it is never out of date:
 *   - a render by the question's preview id (the hash of its XML), variant and language;
 *   - a version's prepared preview by its commit (rememberOpened);
 * and the question's version list, which can change, is a stand-in only (bankData.ts's
 * recallVersions): shown at once, then replaced by the list read again.
 *
 * Renders: the KEPT_RENDERS_IN_PAGE used last (a variant picked again comes back at once too; since
 * 2026-11-11 enough for a whole bank got ready ahead, preview/readyQueue.ts, which stops below it),
 * only those naming no plot and no widget page. The server keeps those for a while only
 * (webapp/server/preview.py's KEPT_PLOTS and KEPT_WIDGETS, the least recently used dropped first,
 * the preloader using them up too), so a render kept here could point at one gone: a broken
 * image. One with plots is asked again; the server answers from its memory (~10 ms), fetching a
 * dropped plot again first. Forgotten when Settings switches the STACK server: the server keys
 * its own by STACK's address, this page by nothing.
 */
export const KEPT_RENDERS_IN_PAGE = 500;   // ~10-30 KB each
const renders = new Map<string, StackReply>();   // in the order last used: the first one goes first
const renderKey = (previewId: string, seed: number, language: string | null) => `${previewId}|${seed}|${language ?? ""}`;
const namesAny = (field: unknown) => Array.isArray(field) ? field.length > 0 : !!field && typeof field === "object" && Object.keys(field).length > 0;
export function keepRender(previewId: string, seed: number, language: string | null, reply: StackReply): void {
  if (namesAny(reply.questionassets) || namesAny(reply.iframes)) return;
  const key = renderKey(previewId, seed, language);
  renders.delete(key);
  renders.set(key, reply);
  while (renders.size > KEPT_RENDERS_IN_PAGE) renders.delete(renders.keys().next().value as string);
}
export function keptRender(previewId: string, seed: number, language: string | null): StackReply | null {
  const key = renderKey(previewId, seed, language);
  const found = renders.get(key);
  if (found === undefined) return null;
  renders.delete(key);   // used now: the last to go
  renders.set(key, found);
  return found;
}
export function forgetKeptRenders(): void { renders.clear(); }

/*
 * The first render that came with a question opened for the preview (api.openVersion) is kept
 * with the others. When STACK failed it, the failure waits here instead, for the preview to show
 * once without asking STACK a second time; never kept, so Try again asks again.
 */
const firstFailures = new Map<string, { status: number; detail: string }>();
export function keepFirstRender(previewId: string, render: FirstRender): void {
  if ("reply" in render) { keepRender(previewId, render.seed, render.language, render.reply); return; }
  if (firstFailures.size > 20) firstFailures.clear();   // only ever a few waiting
  firstFailures.set(renderKey(previewId, render.seed, render.language), { status: render.status, detail: render.detail });
}
export function takeFirstFailure(previewId: string, seed: number, language: string | null): { status: number; detail: string } | null {
  const key = renderKey(previewId, seed, language);
  const found = firstFailures.get(key) ?? null;
  firstFailures.delete(key);
  return found;
}

/*
 * Each version opened in this run, by `${bank}|${path}|${commit}`: its prepared preview, shown at
 * once when the question is opened again, while the page still opens it on the server (that puts
 * it on the sitting, so the chat hears what is on screen). The server may have forgotten the
 * prepared question meanwhile; a check then answers 410, which prepares it again (onExpired).
 */
const opened = new Map<string, Prepared>();
/* The id a version goes by here: its question and its commit, which never changes. */
export function versionIdOf(bank: string, path: string, commit: string): string { return `${bank}|${path}|${commit}`; }
export function rememberOpened(versionId: string, prepared: Prepared): void {
  if (opened.size > 2000) opened.clear();   // a few hundred bytes each; never a store
  opened.set(versionId, prepared);
}
export function openedBefore(versionId: string): Prepared | null { return opened.get(versionId) ?? null; }
