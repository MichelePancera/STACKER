/*
 * The starting page's words for each state (mockup flow 14). Every text
 * from outside (the server's message, a path) goes in as text, never as HTML.
 */

"use strict";

const STATES = {
  failed: {
    title: "STACKER didn't start.",
    text: "Its server didn't answer. Nothing in your banks was changed. Try again; if it happens again, the log says why.",
  },
  settings: {
    title: "Your settings file can't be read.",
    text: "",   // the server's own message, word for word
  },
  stopped: {
    title: "STACKER's server stopped.",
    text: "The window can't reach it any more. Start it again; if it happens again, the log says why.",
    retry: "Start again",
  },
};

const params = new URLSearchParams(location.search);
const state = params.get("state") || "starting";
const shown = STATES[state];
const byId = (id) => document.getElementById(id);

if (!shown) {
  byId("starting").hidden = false;
  // A new app's first start is slow while the computer checks its files: said, so nobody thinks it is stuck.
  setTimeout(() => { byId("starting-says").textContent = "Still starting. The first time takes longer, while your computer checks the new app."; }, 9000);
} else {
  byId("problem").hidden = false;
  byId("problem-title").textContent = shown.title;
  byId("problem-text").textContent = state === "settings" ? params.get("message") || "" : shown.text;
  if (shown.retry) byId("retry").textContent = shown.retry;
  if (state === "settings") {
    byId("show-settings").hidden = false;
    byId("logs").hidden = true;
  } else {
    // Where the shell writes why it didn't start, with the server's last lines.
    byId("log-path").textContent = `${params.get("logs") || ""}\\shell.log`;
  }
  document.title = `${shown.title} STACKER`;
}

const start = window.stackStart;
byId("retry").addEventListener("click", () => start && start.retry());
byId("logs").addEventListener("click", () => start && start.openLogFolder());
byId("show-settings").addEventListener("click", () => start && start.showSettingsFile());
