/* shell.js: pieces every screen shares: the run pill's state, the guide to
   all flows (mockup only), the Help drawer, the Ctrl+K palette. */
"use strict";
(() => {
const { esc, icon, C, M } = MK;

/* ---------- The AI-author story's live state drives the run pill ----------
   phase: null | "thinking" | "waiting" | "building" | "stopping" | "stopped" | "review" */
MK.storyPhase = () => {
  const s = M.story;
  if (!s.started || s.addedToBank || s.ended) return null;
  if (M.route === "plan") return MK.state("plan") === "thinking" ? "thinking" : MK.state("plan") === "error" ? "error" : "waiting";
  if (M.route === "build") {
    const st = MK.state("build");
    if (st === "stopping") return "stopping";
    if (st === "stopped" || st === "down") return "error";
    if (st === "pause") return "waiting";
    if (st === "failed") return "review";
    return "building";
  }
  if (M.route === "review") return MK.state("review") === "added" ? null : "review";
  // Away from the run's pages it keeps going (a run is a job on our server, plan 5.1): a build
  // that is playing or stopping still shows; otherwise where it stood when you left.
  if (s.stopping) return "stopping";
  if (s.buildPlaying) return "building";
  return s.lastPhase || null;
};
/* The story's words for a phase: one copy, read by the pill and by My conversations. */
MK.storyPillLabel = (phase) => {
  const step = MK.buildSteps ? MK.buildSteps()[M.story.buildStep] : null;
  return {
    thinking: "Planner is thinking",
    waiting: "Waiting for you",
    building: step ? step.pill : "Building",
    stopping: "Stopping after this step…",
    error: "Stopped: see the conversation",
    review: "Review ready",
  }[phase];
};
/* A short run on this page: a quick change, a Concierge turn, the AI author writing in the editor.
   It is this tab's live run while it lasts: the pill shows it with Stop, and Ctrl+. and the pill's
   Stop do what the card's or the composer's Stop does (plan §2: three places that act as one). */
MK.pageRun = () => {
  if (M.route === "question" && MK.state("question") === "quick") return { label: "Quick change · checking", time: "0:14", stop: "quick-stop" };
  if (M.route === "questions" && MK.state("questions") === "tidy" && M.tidyReady === false) return { label: "Concierge · reading your bank", time: "", stop: "tidy-stop" };
  if (M.route === "editor" && MK.state("editor") === "readonly") return { label: "AI author is writing", time: "", stop: "ed-ai-stop" };
  return null;
};
/* The pill: a run on this page; else this tab's conversation, as before; or, when this tab holds
   none and others are live, a summary with no Stop that opens My conversations (screens/conversations.js). */
MK.runPillFor = () => {
  const run = MK.pageRun();
  if (run) return C.runPill({ state: "working", label: run.label, time: run.time, act: "go-run" });
  const mine = MK.tabConvPill ? MK.tabConvPill() : null;
  if (mine !== null) return mine;
  const phase = M.tabConv === "c-quad" || !M.tabConv ? MK.storyPhase() : null;
  if (!phase) return (MK.storyStaticPill && MK.storyStaticPill()) || (MK.convSummaryPill ? MK.convSummaryPill() : "");
  const step = MK.buildSteps ? MK.buildSteps()[M.story.buildStep] : null;
  const label = MK.storyPillLabel(phase);
  const state = { thinking: "working", waiting: "waiting", building: "working", stopping: "stopping", error: "error", review: "review" }[phase];
  return C.runPill({ state, label, time: phase === "building" ? (step && step.time) || "" : "" });
};
MK.hasAssistant = () => !!document.getElementById("assistant") || ["question", "plan", "build", "review"].includes(M.route);

/* ---------- The guide: every flow of plan 3.3, every state ---------- */
const FLOWS = [
  { title: "1. First visit (the AI key is optional)", items: [
    ["Sign in", "welcome", "welcome", ["start", "working", "cancelled", "unreachable"]],
    ["Your bank", "setup-bank", "setup-bank", ["choose", "none", "checking", "found", "linked", "readonly", "unreachable", "new", "taken", "waiting", "made", "notseen", "noaccess"]],
    ["AI key (optional)", "setup-ai", "setup-ai", ["empty", "testing", "works", "refused", "skipped"]],
    ["Ready", "setup-ready", "setup-ready", ["normal"]],
  ] },
  { title: "2. Browse and preview", items: [
    ["Questions", "questions", "questions", ["normal", "loading", "empty", "error", "noresults", "select", "concierge"]],
    ["A question", "q-u0702", "question", ["normal", "loading", "notbuild", "down", "older", "warn", "nokey"]],
    ["Gram-Schmidt (matrix answer)", "q-u0908", "question", ["normal", "flag"]],
    ["Multi-part with checkbox", "q-u0613", "question", ["normal"]],
    ["Parsons proof (other bank style)", "q-u0308", "question", ["normal"]],
    ["Versions and compare", "versions-u0908", "versions", ["normal", "loading", "empty", "error"]],
  ] },
  { title: "3. New question: write it myself", items: [
    ["Choose the road", "new", "new", ["choose", "nokey"]],
    ["A blank Moodle-like form", "edit-blank", "editor", ["blank"]],
    ["Check with STACK, then Add to bank", "edit-u0702", "editor", ["normal", "checking", "disagree"]],
  ] },
  { title: "4. New question: with the AI author", items: [
    ["Describe it", "new", "new", ["ai", "draftfail"]],
    ["Plan conversation", "plan", "plan", ["thinking", "questions", "plan", "error"]],
    ["Build, with progress, thinking and Stop", "build", "build", ["s0", "s1", "s2", "s3", "s4", "pause", "stopping", "stopped", "failed", "down"]],
    ["Review: marks to confirm", "review", "review", ["confirm", "no", "draft2", "added"]],
  ] },
  { title: "5. Mixing both ways", items: [
    ["Ask the AI author about one section", "edit-u0908", "editor", ["mixing"]],
    ["Edit by hand while the Planner waits", "review", "review", ["handedit"]],
    ["A quick change through the AI (no plan, no build)", "q-u0702", "question", ["quick", "quickready", "quickkept"]],
  ] },
  { title: "6. Edit by hand (Moodle-like editor)", items: [
    ["The editor", "edit-u0908", "editor", ["normal", "notbuild", "checking", "disagree", "readonly", "offline", "savefail"]],
  ] },
  { title: "7. Save and Add to bank", items: [
    ["Save draft (first time)", "edit-u0908", "editor", ["normal"], "save-first"],
    ["Add to bank", "edit-u0908", "editor", ["normal"], "add-to-bank"],
    ["Several drafts", "edit-u0908", "editor", ["normal"], "several-drafts"],
    ["A colleague added a newer version", "edit-u0908", "editor", ["normal"], "colleague-version"],
  ] },
  { title: "8. Requests and drafts", items: [
    ["Requests", "requests", "requests", ["normal", "empty", "loading", "error"]],
    ["A request: Start working on this", "request-14", "request", ["normal", "claimed", "loading", "error"]],
    ["Drafts, with who is working on what", "drafts", "drafts", ["normal", "empty", "loading", "error"]],
    ["Someone else is working on it", "q-u0908", "question", ["flag"]],
    ["New request", "requests", "requests", ["normal"], "new-request"],
  ] },
  { title: "9. Moodle sync (optional) and the download", items: [
    ["The bank and Moodle", "moodle", "moodle", ["normal", "instep", "notconnected", "loading", "error", "notlinked"]],
    ["Send to Moodle", "moodle-send", "moodle-send", ["blocked", "ready", "progress", "result", "partial", "stopped"]],
    ["Bring from Moodle", "moodle-bring", "moodle-bring", ["preview", "progress", "stopped", "error"]],
    ["Moodle's changes, as a draft", "moodle-changes", "moodle-changes", ["choose", "ready", "error", "added"]],
    ["Remove from Moodle", "moodle-removals", "moodle-removals", ["normal", "ticked", "empty", "error", "result"]],
    ["Link a bank to Moodle", "moodle-link", "moodle-link", ["paste", "checking", "found", "both", "error", "linked"]],
    ["Connect a Moodle site (+ the administrator message)", "settings-moodle", "settings", ["normal", "connect", "testing", "connerror"]],
    ["Download for Moodle (a bank with no link)", "q-venn", "question", ["normal"], "download"],
    ["Download the ticked questions", "questions", "questions", ["select"], "download-selected"],
  ] },
  { title: "10. Materials", items: [
    ["Materials", "materials", "materials", ["normal", "empty", "uploading", "error", "search"]],
  ] },
  { title: "11. Settings and usage", items: [
    ["Settings", "settings-ai", "settings", ["normal", "empty", "testing", "refused"]],
    ["Usage", "usage", "usage", ["normal", "empty", "loading", "error"]],
  ] },
  { title: "12. My conversations", items: [
    ["My conversations", "conversations", "conversations", ["normal", "error", "done", "empty", "loading", "cantload"]],
    ["An ended conversation, opened", "q-u0702", "question", ["pastconv"]],
    ["A run that failed, opened", "q-u0613", "question", ["crashed"]],
    ["Open in another tab", "q-u0702", "question", ["moved"]],
  ] },
  { title: "13. A PreTeXt textbook (draft for Michele)", items: [
    ["Link a book to this bank", "book-link", "book-link", ["paste", "checking", "found", "notbook", "noaccess", "noexercises"]],
    ["The book's exercises", "book", "book", ["normal", "loading", "error"]],
    ["Build one: the exercise goes with you", "new", "new", ["frombook"]],
    ["Put it in the book", "book-embed", "book-embed", ["checks", "ready", "building", "built", "buildfail", "noaccess", "opened"]],
  ] },
  { title: "14. The desktop app (Windows; draft for Michele)", items: [
    ["Starting, and when it can't", "d-start", "d-start", ["starting", "failed", "settings"]],
    ["GitHub (gh's sign-in)", "d-welcome", "d-welcome", ["found", "start", "code", "expired", "unreachable"]],
    ["Your banks: a folder, a copy from GitHub, or a new one", "d-bank", "d-bank", ["folder", "fchecking", "found", "notbank", "nogithub", "readonly", "clone", "cloning", "cloned", "clonefail", "new", "taken", "creating", "created", "unreachable"]],
    ["AI: one provider, or none", "d-ai", "d-ai", ["empty", "testing", "works", "refused"]],
    ["Ready", "d-ready", "d-ready", ["normal"]],
    ["Settings: STACK server", "d-settings-stack", "d-settings", ["normal", "stackslow", "stackdown"]],
    ["Settings: AI keys", "d-settings-keys", "d-settings", ["normal", "empty", "testing", "refused"]],
    ["Settings: banks, GitHub, Moodle, this computer", "d-settings-banks", "d-settings", ["normal"]],
  ] },
];
MK.FLOWS = FLOWS;
const label = (screen, st) => { const s = MK.SCREENS[screen]; const found = s && s.states && s.states.find(([id]) => id === st); return found ? found[1] : st; };

MK.drawer = (id) => {
  if (id === "guide") {
    return `<div class="scrim" data-act="close-drawer" data-scrim="1" style="place-items:stretch;padding:0"><div class="drawer drawer--left" role="dialog" aria-modal="true" aria-labelledby="guide-title">
      <div class="drawer__head"><h2 class="t-h2" id="guide-title">All flows and states</h2>${C.iconBtn("x", "Close", { act: "close-drawer" })}</div>
      <div class="drawer__body">
        <div class="stack-s small">
          <p><b>This is a mockup.</b> Nothing is sent anywhere. The questions are real reference questions from <code>reference/examples/</code>, rendered, marked and tested on STACK when the mockup was built; people, dates, versions and amounts are illustrative.</p>
          <p>Each link opens a screen in one state. The mockup bar's <b>State</b> switch shows the others, and on a question page you can flip to the <b>Conversation-first</b> arrangement.</p>
        </div>
        ${FLOWS.map((f) => `<section class="guide-flow"><h3>${esc(f.title)}</h3>${f.items.map(([name, route, screen, states, dialog]) => `<div class="stack-s"><span class="small">${esc(name)}</span><div class="guide-links">${states.map((st) => `<button type="button" data-act="${dialog ? "guide-dialog" : "guide-go"}" data-arg="${route}|${screen}|${st}${dialog ? "|" + dialog : ""}">${esc(dialog ? "Open" : label(screen, st))}</button>`).join("")}</div></div>`).join("")}</section>`).join("")}
        <section class="guide-flow"><h3>Design system</h3><div class="guide-links"><button type="button" data-act="guide-go" data-arg="design||">Tokens and every component state</button></div></section>
      </div></div></div>`;
  }
  // Help: words used here, keyboard, about. The words are a stacked list at the drawer's width
  // (plain word, what it means, technical name), so nothing hides off to the right; the technical
  // name always shows here, whatever the Settings switch says: mapping them is this list's job.
  return `<div class="scrim" data-act="close-drawer" data-scrim="1" style="place-items:stretch;padding:0"><div class="drawer drawer--right" role="dialog" aria-modal="true" aria-labelledby="help-title">
    <div class="drawer__head"><h2 class="t-h2" id="help-title">Help</h2>${C.iconBtn("x", "Close", { act: "close-drawer" })}</div>
    <div class="drawer__body">
      <section class="stack"><h3 class="t-h3">Words used here</h3>
        <p class="muted small">The words on screen, and the technical names they stand for. Turn on <b>Show technical names</b> in <a href="#settings-display" data-act="close-drawer">Settings → Display</a> to see these beside the plain words everywhere.</p>
        <dl class="glossary">${MK.data.glossary.map(([w, t, d]) => `<div class="glossary__item"><dt>${esc(w)}</dt><dd>${esc(d)}</dd><dd class="tech"><span class="sr-only">Technical name: </span>${esc(t)}</dd></div>`).join("")}</dl></section>
      <section class="stack"><h3 class="t-h3">Keyboard</h3>
        <table class="dtable"><tbody>${[["Ctrl K", "Go to or do anything"], ["Ctrl Enter", "Send a message (Enter makes a new line)"], ["Ctrl .", "Stop or end the assistant, from anywhere. Esc never stops."], ["Alt J", "Jump to what needs you"], ["Ctrl S", "Save draft (editor)"], ["Esc", "Close a dialog or menu"]].map(([k, d]) => `<tr><td><kbd>${k}</kbd></td><td class="wrap">${d}</td></tr>`).join("")}</tbody></table>
        <p class="muted small">Whether every browser lets a page use Ctrl K and Ctrl . is still to check.</p></section>
      <section class="stack"><h3 class="t-h3">What costs money</h3><p class="small">Only messages to the assistants, with your AI key. Browsing, trying questions, editing by hand, checking with STACK, saving, adding to the bank and syncing with Moodle are never charged.</p></section>
      <section class="stack"><h3 class="t-h3">Show me around again</h3>${C.btn("Start the tour", { act: "toast", arg: "The tour shows three tips: New question, the assistant's box, and where Stop appears." })}</section>
    </div></div></div>`;
};
MK.ACTIONS["guide-dialog"] = (spec) => {
  const [route, screen, st, dialog] = spec.split("|");
  M.drawer = null;
  if (screen && st) M.st[screen] = st;
  location.hash = route;
  M.dialog = { id: dialog };
};

/* ---------- Ctrl+K: go to or do ----------
   Built from the bank you're in: its own questions; Drafts and Requests only when it has some (the same
   test as its tabs, decision 45); Moodle's actions only on a bank linked to Moodle, and the book only on
   one that feeds a book (Moodle is optional, plan §4). Places are nouns, actions verbs. */
function paletteItems(q) {
  const b = MK.data.banks[M.bankId];
  const work = MK.bankWork ? MK.bankWork() : { drafts: 0, requests: 0 };
  const mine = MK.data.questions.filter((x) => x.bank === M.bankId && x.moodle !== "only" && !(x.story && !M.story.addedToBank));
  // Unsearched: three questions to show the kind (those with a preview first); searched: every match.
  const qs = q ? mine : [...mine.filter((x) => x.sample), ...mine.filter((x) => !x.sample)].slice(0, 3);
  const inCat = (x) => `Question${x.cat && x.cat !== "(no category)" ? ` · ${x.cat}` : ""}`;
  return [
    ["Questions", "Place", "#questions"], ...(work.drafts ? [["Drafts", "Place", "#drafts"]] : []), ...(work.requests ? [["Requests", "Place", "#requests"]] : []),
    ["Materials", "Place", "#materials"], ["My conversations", "Place", "#conversations"],
    ...(b.link ? [["The bank and Moodle", "Place", "#moodle"]] : []), ...(b.book ? [["The book", "Place", "#book"]] : []),
    ...qs.map((x) => [x.title, inCat(x), `#q-${x.id}`]), ...qs.slice(0, q ? 3 : 1).map((x) => [`Edit ${x.title}`, "Action", `#edit-${x.id}`]),
    ["New question", "Action", "#new"],
    ...(b.link ? [["Send to Moodle", "Action", "#moodle-send"], ["Bring from Moodle", "Action", "#moodle-bring"]] : [[b.book || !MK.book ? "Link this bank to Moodle" : "Link this bank to Moodle or a book", "Setting · Banks", "#settings-banks"]]),
    ["AI author: set thinking effort…", "Setting · now: low", "#settings-assistant"], ["Planner: set thinking effort…", "Setting · now: medium", "#settings-assistant"], ["Reference picker: Claude Haiku 4.5 takes no effort setting", "Setting", "#settings-assistant"],
    ["AI keys", "Setting", "#settings-ai"], ["Show technical names", "Setting · Display", "#settings-display"], ["Connect a Moodle site", "Setting", "#settings-moodle"], ["Usage", "Place", "#usage"], ["Design system (mockup)", "Mockup", "#design"],
  ];
}
/* The palette is a combobox with a list (the WAI-ARIA pattern): focus stays in the box, the arrow
   keys move the highlighted result, Enter opens it, and the number of results is read out.
   Typing redraws only the list, so no keystroke is lost. */
const paletteHits = () => {
  const q = (M.form.palette || "").toLowerCase();
  return paletteItems(q).filter(([t, k]) => !q || t.toLowerCase().includes(q) || k.toLowerCase().includes(q));
};
const paletteOptions = (hits) => hits.map(([t, k, href], i) => `<li role="option" id="palette-opt-${i}" class="palette__opt" aria-selected="${i === (M.paletteActive || 0)}" data-act="palette-go" data-arg="${href}"><span>${esc(t)}</span><span class="muted small">${esc(k)}</span></li>`).join("");
const paletteEmpty = () => `Nothing matches “${esc(M.form.palette || "")}”.`;
MK.palette = () => {
  const hits = paletteHits();
  M.paletteActive = Math.min(M.paletteActive || 0, Math.max(hits.length - 1, 0));
  return `<div class="scrim" data-act="close-palette" data-scrim="1"><div class="dialog palette" role="dialog" aria-modal="true" aria-label="Go to or do">
    <div style="padding:12px 12px 0"><input class="input" id="palette-input" type="text" role="combobox" aria-expanded="${hits.length > 0}" aria-controls="palette-list" aria-autocomplete="list" ${hits.length ? `aria-activedescendant="palette-opt-${M.paletteActive}"` : ""} data-model="palette" value="${esc(M.form.palette || "")}" placeholder="Go to or do… (questions, actions, settings)" aria-label="Go to or do" autocomplete="off" spellcheck="false"></div>
    <ul class="palette__list" id="palette-list" role="listbox" aria-label="Results" ${hits.length ? "" : "hidden"}>${paletteOptions(hits)}</ul>
    <p class="muted small palette__empty" id="palette-empty" ${hits.length ? "hidden" : ""}>${paletteEmpty()}</p></div></div>`;
};
/* Redraw the results in place and say how many there are. */
function paletteRefresh(announceCount) {
  const hits = paletteHits();
  M.paletteActive = Math.min(M.paletteActive || 0, Math.max(hits.length - 1, 0));
  const list = document.getElementById("palette-list");
  const input = document.getElementById("palette-input");
  const empty = document.getElementById("palette-empty");
  if (!list || !input) return;
  list.innerHTML = paletteOptions(hits);
  list.hidden = !hits.length;
  empty.hidden = !!hits.length;
  empty.innerHTML = paletteEmpty();
  input.setAttribute("aria-expanded", String(hits.length > 0));
  if (hits.length) input.setAttribute("aria-activedescendant", `palette-opt-${M.paletteActive}`); else input.removeAttribute("aria-activedescendant");
  const opt = document.getElementById(`palette-opt-${M.paletteActive}`);
  if (opt) opt.scrollIntoView({ block: "nearest" });
  if (announceCount) MK.announce(hits.length ? `${MK.plural(hits.length, "result")}.` : `Nothing matches ${M.form.palette || ""}.`, { replace: true });
}
MK.ACTIONS["close-palette"] = () => { M.palette = false; };
MK.ACTIONS["palette-go"] = (href) => { M.palette = false; M.form.palette = ""; M.paletteActive = 0; MK.go(href.slice(1)); };
document.addEventListener("input", (e) => { if (e.target.id === "palette-input") { M.paletteActive = 0; paletteRefresh(true); } });
document.addEventListener("keydown", (e) => {
  if (e.target.id !== "palette-input" || !["ArrowDown", "ArrowUp", "Home", "End", "Enter"].includes(e.key)) return;
  const n = paletteHits().length;
  if (!n) return;
  e.preventDefault();
  if (e.key === "Enter") { const opt = document.getElementById(`palette-opt-${M.paletteActive || 0}`); if (opt) opt.click(); return; }
  const i = M.paletteActive || 0;
  M.paletteActive = e.key === "Home" ? 0 : e.key === "End" ? n - 1 : (i + (e.key === "ArrowDown" ? 1 : -1) + n) % n;
  paletteRefresh(false);
});
})();
