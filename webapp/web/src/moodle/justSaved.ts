/*
 * "Just saved": the quiz editor's ending, shown on the quiz's page as its Next bar
 * (next/quiz.json "saved": "Done. Saved as a draft", with Add to bank).
 *
 * The editor saves, then opens the quiz's page (or steps back to it), which asks here once.
 * The mark is kept in memory, not in the address or the history entry, so a reload or a later
 * visit shows the quiz as it stands, not the ending again.
 */
let justSaved: string | null = null;
const savedKey = (bank: string, stem: string) => `${bank}\n${stem}`;

/* The quiz editor saved this quiz (with a change): its page shows the Next bar once. */
export function markQuizSaved(bank: string, stem: string): void { justSaved = savedKey(bank, stem); }

/* Whether this quiz was just saved (reading doesn't forget it: React may ask twice in development). */
export function wasJustSaved(bank: string, stem: string): boolean { return justSaved === savedKey(bank, stem); }

/* The quiz's page has shown it: the next visit shows the quiz as it stands. */
export function forgetJustSaved(bank: string, stem: string): void { if (wasJustSaved(bank, stem)) justSaved = null; }
