/*
 * The category a new question starts in (walk finding V37, 2026-10-30): the last one this person
 * used for a new question in this bank, else the top of the bank. Every new question used to
 * start at the top, so someone writing a unit's questions picked its category again each time.
 *
 * Remembered in this browser, per bank, when a new question is started with it, on either road:
 * + New question's Make the question (the draft is made with it) and Write it myself's form, and the issue's
 * Start working on it (the draft is made with it). "" is the top of the bank, remembered too:
 * the last choice is the default, whichever it was. A remembered category the bank no longer
 * has (moved, emptied) gives the top again.
 */

const keyFor = (bank: string) => `stack-authoring.new-category.${bank}`;

/* The category to show first for a new question in `bank`: the last one used, if the bank still has it. */
export function lastNewCategory(bank: string, categories: string[]): string {
  let last: string | null = null;
  try { last = localStorage.getItem(keyFor(bank)); } catch { /* storage blocked: the top */ }
  return last && categories.includes(last) ? last : "";
}

/* A new question was started in `category` ("" the top): the next one in `bank` starts there too. */
export function rememberNewCategory(bank: string, category: string): void {
  try { localStorage.setItem(keyFor(bank), category); } catch { /* storage blocked: not remembered */ }
}
