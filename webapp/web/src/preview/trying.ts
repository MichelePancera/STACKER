/*
 * When somebody last tried an answer in a preview: a page that moves by itself waits until they have read their marks
 * (T54, 2026-12-31: the question was finished, the page went to its editor, and the test being typed was lost).
 */
let last = 0;
export const triedNow = () => { last = Date.now(); };
/* How long still to wait, in ms; 0 when nobody is trying. */
// 20 s, not 10: the next answer was being typed 11 s after the last mark, and the page went (T54 again, 2026-12-31).
export const tryingFor = () => Math.max(0, last + 20_000 - Date.now());
