/* shared.js: small actions several screens use. */
"use strict";
(() => {
const { M } = MK;
/* Close the dialog and say what happened. */
MK.ACTIONS.done = (text) => { M.dialog = null; MK.toast(text, { done: true }); };
/* STACK's "Try now" when it still doesn't answer: an error toast; the card that offered it stays. */
MK.ACTIONS["stack-retry"] = () => { MK.toast("Still no answer from STACK. Nothing is lost; we'll keep trying.", { tone: "error" }); };
/* The composer's "Type a message first." goes as soon as you type (no redraw, so typing isn't interrupted). */
document.addEventListener("input", (e) => {
  if (!M.composerError || e.target.id !== `composer-${M.composerError}`) return;
  document.getElementById(`composer-err-${M.composerError}`)?.remove();
  e.target.removeAttribute("aria-invalid"); e.target.removeAttribute("aria-describedby");
  M.composerError = null;
});
/* No banner across every page in the normal state; screens show their own. */
MK.globalBanner = () => "";
})();
