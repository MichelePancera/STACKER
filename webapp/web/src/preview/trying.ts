/*
 * When somebody last tried an answer in a preview: a page that moves by itself waits until they have read their marks
 * (T54, 2026-12-31: the question was finished, the page went to its editor, and the test being typed was lost).
 */
let last = 0;
export const triedNow = () => { last = Date.now(); };
/* How long still to wait, in ms; 0 when nobody is trying. */
export const tryingFor = () => Math.max(0, last + 10_000 - Date.now());
