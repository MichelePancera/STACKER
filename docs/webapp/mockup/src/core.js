/* core.js: the mockup's shared helpers, icon set and state.
   Plain scripts sharing one global, MK, so the mockup needs no build tools
   beyond build.py, which only inlines these files into one page. */
"use strict";
window.MK = window.MK || {};

/* Escape text for HTML. Every value that is not markup goes through esc(). */
MK.esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const esc = MK.esc;

/* Join class names, skipping empty ones. */
MK.cx = (...names) => names.filter(Boolean).join(" ");

/* A unique id for aria-describedby and friends. */
let uid = 0;
MK.uid = (prefix = "id") => `${prefix}-${++uid}`;

/* ---------- Icons: 24 px grid, 1.8 stroke, drawn for this mockup ---------- */
const ICON_PATHS = {
  plus: '<path d="M12 5v14M5 12h14"/>',
  "chev-down": '<path d="M6 9l6 6 6-6"/>',
  "chev-left": '<path d="M15 18l-6-6 6-6"/>',
  "chev-right": '<path d="M9 6l6 6-6 6"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7"/>',
  x: '<path d="M6 6l12 12M18 6L6 18"/>',
  alert: '<path d="M12 3.5l9 16H3z"/><path d="M12 10v4.5M12 17.2v.1"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.6v.1"/>',
  stop: '<rect x="7" y="7" width="10" height="10" rx="1.5" fill="currentColor" stroke="none"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.3-4.3"/>',
  download: '<path d="M12 4v11M7.5 10.5L12 15l4.5-4.5M5 19.5h14"/>',
  upload: '<path d="M12 19V8M7.5 12.5L12 8l4.5 4.5M5 4.5h14"/>',
  send: '<path d="M4 12h13M13 7l5 5-5 5"/><path d="M20.5 5v14"/>',
  bring: '<path d="M20 12H7M11 7l-5 5 5 5"/><path d="M3.5 5v14"/>',
  sync: '<path d="M5 8h13l-3.5-3.5M19 16H6l3.5 3.5"/>',
  refresh: '<path d="M19.5 12a7.5 7.5 0 1 1-2.2-5.3"/><path d="M19.5 4.5v4.5H15"/>',
  external: '<path d="M14 4.5h5.5V10M19.5 4.5L11 13M17.5 14v4.5a1 1 0 0 1-1 1h-11a1 1 0 0 1-1-1v-11a1 1 0 0 1 1-1H10"/>',
  help: '<circle cx="12" cy="12" r="9"/><path d="M9.6 9.3a2.5 2.5 0 1 1 3.4 2.3c-.6.3-1 .8-1 1.5v.6M12 16.8v.1"/>',
  menu: '<path d="M4 7h16M4 12h16M4 17h16"/>',
  more: '<circle cx="6" cy="12" r="1.4" fill="currentColor" stroke="none"/><circle cx="12" cy="12" r="1.4" fill="currentColor" stroke="none"/><circle cx="18" cy="12" r="1.4" fill="currentColor" stroke="none"/>',
  user: '<circle cx="12" cy="8.5" r="3.5"/><path d="M5 20c.8-3.6 3.6-5.5 7-5.5s6.2 1.9 7 5.5"/>',
  file: '<path d="M7 3.5h7l4.5 4.5v12.5H7z"/><path d="M14 3.5V8h4.5"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
  spark: '<path d="M12 3.5l1.9 5.3 5.6 1.7-5.6 1.8L12 17.6l-1.9-5.3-5.6-1.8 5.6-1.7z"/><path d="M18.5 16.5l.7 1.8 1.8.7-1.8.7-.7 1.8-.7-1.8-1.8-.7 1.8-.7z"/>',
  edit: '<path d="M4.5 19.5h4l10-10-4-4-10 10z"/><path d="M13 7l4 4"/>',
  undo: '<path d="M9 14.5L4.5 10 9 5.5"/><path d="M4.5 10H14a5.5 5.5 0 0 1 0 11h-3"/>',
  redo: '<path d="M15 14.5l4.5-4.5L15 5.5"/><path d="M19.5 10H10a5.5 5.5 0 0 0 0 11h3"/>',
  key: '<circle cx="8" cy="15.5" r="4"/><path d="M11 12.5l8.5-8.5M16.5 7l2.5 2.5"/>',
  link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
  lock: '<rect x="5.5" y="10.5" width="13" height="9.5" rx="1.5"/><path d="M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5"/>',
  eye: '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/>',
  trash: '<path d="M5 7h14M10 7V4.5h4V7M7 7l1 13h8l1-13"/>',
  play: '<path d="M8 5.5v13l10-6.5z" fill="currentColor" stroke="none"/>',
  book: '<path d="M4.5 5.5c2.5-1 5-1 7.5.5v13c-2.5-1.5-5-1.5-7.5-.5zM19.5 5.5c-2.5-1-5-1-7.5.5v13c2.5-1.5 5-1.5 7.5-.5z"/>',
  flag: '<path d="M6 21V4.5M6 5h11l-2 4 2 4H6"/>',
  copy: '<rect x="8.5" y="8.5" width="11" height="11" rx="1.5"/><path d="M15.5 8.5V5.5a1 1 0 0 0-1-1h-9a1 1 0 0 0-1 1v9a1 1 0 0 0 1 1h3"/>',
  question: '<path d="M5 4.5h14v15H5z"/><path d="M8.5 9h7M8.5 12.5h7M8.5 16h4"/>',
  tree: '<circle cx="6" cy="6" r="2.2"/><circle cx="18" cy="6" r="2.2"/><circle cx="12" cy="18" r="2.2"/><path d="M8 7.5l3 8.5M16 7.5l-3 8.5M8.2 6h7.6"/>',
  chat: '<path d="M4.5 5.5h15v10h-8l-4.5 4v-4h-2.5z"/>',
  layout: '<rect x="3.5" y="4.5" width="17" height="15" rx="1.5"/><path d="M14 4.5v15"/>',
  keyboard: '<rect x="3" y="6.5" width="18" height="11" rx="1.5"/><path d="M7 10h.1M10.5 10h.1M14 10h.1M17.5 10h.1M7.5 14h9"/>',
  pause: '<path d="M9 6v12M15 6v12"/>',
  inbox: '<path d="M4 13.5l2.5-8h11l2.5 8v5H4z"/><path d="M4 13.5h4.5l1 2h5l1-2H20"/>',
  draft: '<path d="M6 3.5h8l4 4v13H6z"/><path d="M9 13.5l2 2 4-4"/>',
  settings: '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
  clip: '<path d="M19 11.5l-7.2 7.2a4.5 4.5 0 0 1-6.4-6.4l7.6-7.6a3 3 0 0 1 4.2 4.2l-7.4 7.4a1.5 1.5 0 0 1-2.1-2.1l6.8-6.8"/>',
};
/* An unknown name says so in the console (and smoke_test.py fails on it) rather than drawing an empty box. */
MK.icon = (name, extra = "") => {
  if (!ICON_PATHS[name]) console.error(`MK.icon: no icon called "${name}"`);
  return `<svg class="icon ${extra}" viewBox="0 0 24 24" aria-hidden="true" focusable="false">${ICON_PATHS[name] || ""}</svg>`;
};
MK.ICON_NAMES = Object.keys(ICON_PATHS);

/* The product mark: one row of tiles making an arch, a bridge (Michele, 2026-10-05:
   "keep the stacked tiles, but they should make an arch, like a bridge ... one layer";
   then "a more curved/taller bridge"). Generated by tools/brand_mark.py: seven tiles
   on a half ellipse, feet flat on the ground. */
MK.brandMark = () => `<svg class="brand__mark" viewBox="0 0 26 26" aria-hidden="true" focusable="false">
  <rect x="1" y="1" width="24" height="24" rx="6" fill="var(--accent)"/>
  <path fill="var(--on-accent)" d="M23.40 18.80 L23.38 18.00 L23.30 17.21 L23.18 16.42 L23.01 15.64 L22.79 14.88 L22.52 14.14 L19.32 15.54 L19.49 16.06 L19.64 16.59 L19.75 17.14 L19.83 17.69 L19.88 18.24 L19.90 18.80ZM22.21 13.40 L21.88 12.77 L21.52 12.15 L21.13 11.57 L20.71 11.01 L20.25 10.48 L19.76 9.99 L17.49 12.65 L17.81 12.99 L18.11 13.36 L18.39 13.75 L18.66 14.16 L18.89 14.59 L19.11 15.03ZM19.20 9.48 L18.66 9.07 L18.09 8.69 L17.51 8.35 L16.91 8.05 L16.30 7.80 L15.67 7.59 L14.77 10.97 L15.19 11.12 L15.60 11.29 L15.99 11.50 L16.38 11.74 L16.75 12.00 L17.11 12.29ZM14.96 7.41 L14.31 7.29 L13.66 7.22 L13.00 7.20 L12.34 7.22 L11.69 7.29 L11.04 7.41 L11.70 10.84 L12.13 10.76 L12.56 10.72 L13.00 10.70 L13.44 10.72 L13.87 10.76 L14.30 10.84ZM10.33 7.59 L9.70 7.80 L9.09 8.05 L8.49 8.35 L7.91 8.69 L7.34 9.07 L6.80 9.48 L8.89 12.29 L9.25 12.00 L9.62 11.74 L10.01 11.50 L10.40 11.29 L10.81 11.12 L11.23 10.97ZM6.24 9.99 L5.75 10.48 L5.29 11.01 L4.87 11.57 L4.48 12.15 L4.12 12.77 L3.79 13.40 L6.89 15.03 L7.11 14.59 L7.34 14.16 L7.61 13.75 L7.89 13.36 L8.19 12.99 L8.51 12.65ZM3.48 14.14 L3.21 14.88 L2.99 15.64 L2.82 16.42 L2.70 17.21 L2.62 18.00 L2.60 18.80 L6.10 18.80 L6.12 18.24 L6.17 17.69 L6.25 17.14 L6.36 16.59 L6.51 16.06 L6.68 15.54Z"/></svg>`;

/* ---------- The mockup's state ----------
   Two kinds live here: the mockup's own controls (arrangement, notes,
   theme) and the pretend app's data (who has an AI key, how far the
   build got, which marks were confirmed...). Nothing is sent anywhere. */
MK.M = {
  route: "questions",       // the screen; also the URL's #anchor
  st: {},                   // per-screen state shown, keyed by screen id: "normal", "loading", ...
  selecting: false,         // the bank's list shows ticks (after Select); one view, decision 45
  arrangement: "guided",    // question page: "guided" or "conversation" (plan 3.6)
  notes: false,             // mockup notes visible (off by default since 2026-10-05: "too much text")
  chatOpen: true,           // the assistant panel beside the list or the question; × closes it
  previewHidden: false,     // the editor's live preview, hidden with its own button
  catFilter: "",            // the questions page's Category dropdown ("" = all)
  collapsedCats: {},        // category groups folded in the list, by category name
  attached: null,           // { name, part } a file from Materials riding with the next message
  matBanks: {},             // a material's banks after your changes: { id: { bankId: "shared" | "private" } }
  chatFiles: [],            // files and screenshots attached to the next message: { name, kind: "image" | "file", url, size }
  quickKept: null,          // a kept quick change: "bank" (added as a new version) or "draft"
  theme: "system",
  techNames: false,         // "Show technical names": a Settings switch, off by default (decision 45)
  // The pretend app
  signedIn: true,
  hasAiKey: true,
  bankId: "la",
  questionId: "u0702",
  editorId: "u0908",
  settingsSection: "ai",
  qFilter: "",
  selected: {},             // ticked question rows
  openMenu: null,           // id of the open popover
  dialog: null,             // { id, arg }
  drawer: null,             // "help" | "guide" | null
  palette: false,
  toast: null,
  sheetOpen: false,         // the assistant's bottom sheet on tablets
  assistantTab: "conversation",
  previewLang: "en",
  previewAnswers: {},       // what the viewer typed in a preview, by question
  previewResult: {},        // graded result shown, by question
  teacherOpen: false,
  form: {},                 // text typed into composers and fields, by key
  // The AI-author story (request #14 -> plan -> build -> review -> bank)
  story: {
    started: false,         // a draft exists for the new question
    planStage: "plan",      // "thinking" | "questions" | "plan"
    build: 1,               // Build 1 or Build 2
    buildStep: 0,           // index into the build's steps
    buildPlaying: false,
    reviewMark: null,       // null | "yes" | "no"
    addedToBank: false,
    sentToMoodle: false,
    road: "write",          // "write" (by hand) or "ai" for the New question choice
  },
  claimed: {},              // requests and questions you started working on
  pickedVersion: null,      // { id, v } the version picked in a question's version menu (its Older version state)
  downloaded: {},           // questions downloaded for Moodle this session: { id: version } (the repeat-import warning)
  continued: {},            // drafts you joined despite the "working on it" flag
  savedDrafts: {},          // editor saves, by question
  handNew: false,           // the hand story: the blank form filled "as if I had typed it"
  handChecked: false,       // ...then checked with STACK (its road's second step)
  handAdded: {},            // questions added to the bank from the editor, by id (their road and badge)
  editorOpenSection: { u0908: "prt", u0702: "text", quad: "prt", blank: "text" },
  editorOpenNode: 3,
  editorUnsaved: 2,
  moodle: { sent: false, brought: false, choice: {}, removalsTicked: {}, broughtAdded: false },
  materialsSearch: "",
  // My conversations (decision 9): a conversation is a job on our server; a tab holds one at a time.
  tabConv: "c-quad",        // the conversation this tab holds (the AI-author story's, as before)
  convOpen: null,           // a conversation opened from My conversations (an ended one shows read-only)
  convOpenAt: null,         // ...and the page it was opened on; leaving that page closes it
  conv: { othersLive: false, rows: {} }, // other tabs' live conversations shown in the pill; rows changed here (Stop, End, opened)
  // A PreTeXt textbook (plan 6.1, a draft for Michele to shape): screens/textbook.js
  bookEx: "exercise-one-mean-ci-bears", // the exercise being put in the book
  fromBook: null,           // the exercise handed to New question ("Build it")
  bankBeforeBook: null,     // the bank to go back to after the guide opened a book screen
  bookOpened: {},           // pull requests opened here, by exercise: { id: number }
  openChapters: { 23: true }, // chapters unfolded in the book's list, by number (only chapter 23 at first)
  bookExample: false,       // the built page's "Show new example question" pressed
  lastFocusKey: null,
};

/* A screen's current state id ("normal" unless the mockup bar picked another). */
MK.state = (screen) => MK.M.st[screen] || "normal";

/* ---------- Registries the screen files fill ---------- */
MK.SCREENS = {};   // id -> { title, flow, states: [[id, label], ...], render() }
MK.ACTIONS = {};   // name -> (arg, el, event) => void
MK.DIALOGS = {};   // id -> (arg) => html

/* Format helpers. */
MK.fmtMoney = (n) => `$${n.toFixed(2)}`;
/* A sample's render in the preview language, else English, else whatever it has. */
MK.renderOf = (sample) => sample.render[MK.M.previewLang] || sample.render.en || Object.values(sample.render)[0];
MK.plural = (n, one, many) => `${n} ${n === 1 ? one : many || one + "s"}`;

/* Safe localStorage: per-viewer conveniences only. */
MK.store = {
  get(key, fallback) { try { const v = localStorage.getItem("stack-mockup:" + key); return v === null ? fallback : JSON.parse(v); } catch (e) { return fallback; } },
  set(key, value) { try { localStorage.setItem("stack-mockup:" + key, JSON.stringify(value)); } catch (e) { /* private window: fine */ } },
};
