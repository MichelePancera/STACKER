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
import type { Prepared } from "../api";

/* The language multilingual questions open in (Settings → Language), kept in this window; English otherwise. */
export const PREVIEW_LANGUAGE_KEY = "stack-authoring.preview-language";
export function preferredPreviewLanguage(): string | null {
  try { return localStorage.getItem(PREVIEW_LANGUAGE_KEY); } catch { return null; }
}

export const lastShown = new Map<string, { seed: number; language: string | null }>();

/* The key a question goes by, whatever its version (the preview's questionKey). */
export function questionPreviewKey(bank: string, path: string): string { return `${bank}|${path}`; }
/* The key a question's version goes by, here and as the preview's versionKey on both pages. */
export function previewKey(bank: string, path: string, version: number | string): string { return `${questionPreviewKey(bank, path)}|${version}`; }
/* Whether a version's key is one of this question's. */
export function isVersionOf(versionKey: string, questionKey: string): boolean { return versionKey.startsWith(`${questionKey}|`); }

const handedOver = new Map<string, Prepared>();
export function handOverPreview(key: string, prepared: Prepared): void { handedOver.set(key, prepared); }
export function handedOverPreview(key: string): Prepared | null { return handedOver.get(key) ?? null; }
