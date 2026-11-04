/*
 * The relay of the preview's own window (window.html; src/preview/StudentPreview.tsx).
 *
 * The preview's frame takes messages only from the window holding it (frame.js:
 * event.source === window.parent), and a message's source is the window whose script
 * sends it. The app's code runs in the main window, so in here it sends through this
 * function, which belongs to this window: the frame then sees its own parent.
 */
window.keptRelay = function (target, message) {
  target.postMessage(message, "*");
};
