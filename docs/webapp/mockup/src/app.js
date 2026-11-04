/* app.js: routing, the app shell (top bar), the mockup bar, events, focus.
   Every view has its own address (#questions, #q-u0702, #edit-u0908 ...).
   A click either follows a link (navigation) or runs MK.ACTIONS[data-act]. */
"use strict";
(() => {
const { esc, icon, C, M } = MK;

/* ---------- Routes ---------- */
function parseRoute(hash) {
  const h = (hash || "").replace(/^#/, "") || "start";
  let m;
  if ((m = /^q-(\w+)$/.exec(h))) { M.questionId = m[1]; return "question"; }
  if ((m = /^edit-(\w+)$/.exec(h))) { M.editorId = m[1]; return "editor"; }
  if ((m = /^versions-(\w+)$/.exec(h))) { M.questionId = m[1]; return "versions"; }
  if ((m = /^request-(\d+)$/.exec(h))) { M.requestN = +m[1]; return "request"; }
  // "workspace" is the old name of Display, kept so old links still land.
  if ((m = /^settings-(\w+)$/.exec(h))) { M.settingsSection = m[1] === "workspace" ? "display" : m[1]; return "settings"; }
  if ((m = /^d-settings-(\w+)$/.exec(h))) { M.dSettingsSection = m[1]; return "d-settings"; }
  if (h === "start") return "questions";
  return MK.SCREENS[h] ? h : "questions";
}
MK.go = (hash) => { if (location.hash === "#" + hash) render(); else location.hash = hash; };
/* The id of the screen whose states the mockup bar offers. */
const screenOf = () => M.route;

/* ---------- Top bar ---------- */
function topBar() {
  const bank = MK.data.banks[M.bankId];
  const r = M.route;
  const pill = MK.runPillFor ? MK.runPillFor() : "";
  const sync = MK.syncChipFor ? MK.syncChipFor() : "";
  const bankMenu = C.menu("bank", [
    { label: "Your banks (real, from your clones)" },
    ...Object.values(MK.data.banks).filter((b) => b.real).map((b) => ({ text: b.name, hint: `${b.count} questions`, act: "switch-bank", arg: b.id, checked: b.id === M.bankId })),
    "sep",
    { label: "Mockup story banks" },
    ...Object.values(MK.data.banks).filter((b) => !b.real).map((b) => ({ text: b.name, hint: b.link ? "linked to Moodle" : "", act: "switch-bank", arg: b.id, checked: b.id === M.bankId })),
    "sep",
    { text: "Manage banks", icon: "settings", href: "#settings-banks" },
  ]);
  // My conversations (decision 9) heads your menu; its hint counts what needs you, in words.
  // Counted only when the pill can show it too (after a visit to My conversations), so the
  // menu and the top bar never disagree about something waiting for you.
  const needYou = MK.convNeedsYou && M.conv.othersLive ? MK.convNeedsYou() : 0;
  const needHint = needYou ? `${needYou} need${needYou === 1 ? "s" : ""} you` : "";
  const userMenu = C.menu("user", [
    { html: `<div class="menu__label"><b>${esc(MK.data.user.name)}</b><br><span class="muted small">@${esc(MK.data.user.handle)} on GitHub</span></div>` },
    "sep",
    { text: "My conversations", icon: "chat", href: "#conversations", hint: needHint },
    { text: "Settings", icon: "settings", href: "#settings-ai" },
    { text: "Usage", icon: "clock", href: "#usage" },
    { text: "Materials", icon: "book", href: "#materials" },
    "sep",
    { text: "Sign out", icon: "external", act: "sign-out" },
  ], { right: true });
  const helpBtn = `<span class="topbar__help">${C.iconBtn("help", "Help and words used here", { act: "open-drawer", arg: "help" })}</span>`;
  // One top bar (decision 45): no Places links (Materials is in your menu) and no palette
  // button (Ctrl+K still opens it; Help → Keyboard lists it).
  return `<header class="topbar">
    <a class="brand" href="#questions">${MK.brandMark()}<span class="brand__name">STACK authoring</span><span class="sr-only"> (home, your questions)</span></a>
    <span class="topbar__sep" aria-hidden="true"></span>
    <div class="popover-anchor topbar__bank"><button type="button" class="bank-switch" title="${esc(bank.name)}" data-act="toggle-menu" data-arg="bank" aria-expanded="${M.openMenu === "bank"}" aria-haspopup="menu" data-focus-key="bank-switch"><span class="sr-only">Bank: </span><span class="bank-switch__name">${esc(bank.name)}</span>${icon("chev-down")}</button>${bankMenu}</div>
    <span class="topbar__spacer"></span>
    ${sync}${pill}
    ${C.btn("New question", { kind: "secondary", icon: "plus", href: "#new", cls: "new-q-btn", label: "New question" }).replace("<span>New question</span>", '<span class="new-q-btn__label">New question</span>')}
    ${helpBtn}
    <div class="popover-anchor"><button type="button" class="icon-btn" data-act="toggle-menu" data-arg="user" aria-expanded="${M.openMenu === "user"}" aria-haspopup="menu" aria-label="Your menu: ${esc(MK.data.user.name)}${needYou ? `, ${MK.plural(needYou, "conversation needs", "conversations need")} you` : ""}" data-focus-key="user-menu"><span class="avatar" aria-hidden="true">${esc(MK.data.user.initial)}</span></button>${userMenu}</div>
  </header>`;
}

/* ---------- Mockup bar: outside the product ---------- */
function mockupBar() {
  const screen = MK.SCREENS[screenOf()];
  const states = screen && screen.states ? screen.states : [];
  const current = MK.state(screenOf());
  const stateSeg = states.length > 1 ? `<span class="mk-bar__where">State</span><div class="mk-seg" role="group" aria-label="Show this screen in another state">${states.map(([id, label]) => `<button type="button" aria-pressed="${id === current}" data-act="mk-state" data-arg="${id}">${esc(label)}</button>`).join("")}</div>` : "";
  const arrangement = ["question", "plan", "build", "review"].includes(M.route)
    ? `<span class="mk-bar__sep"></span><div class="mk-seg" role="group" aria-label="Question page arrangement">${[["guided", "Guided"], ["conversation", "Conversation-first"]].map(([id, l]) => `<button type="button" aria-pressed="${M.arrangement === id}" data-act="mk-arrangement" data-arg="${id}">${l}</button>`).join("")}</div>` : "";
  return `<div class="mk-bar" role="region" aria-label="Mockup controls (not part of the product)">
    <span class="mk-bar__tag">Mockup</span>
    <button type="button" class="mk-btn" data-act="open-drawer" data-arg="guide" data-focus-key="mk-guide">${icon("menu")}All flows and states</button>
    <span class="mk-bar__where">Screen: <b>${esc(screen ? screen.title : "")}</b></span>
    ${stateSeg}${arrangement}
    <span class="mk-bar__sep"></span>
    <button type="button" class="mk-btn" role="switch" aria-checked="${M.notes}" data-act="toggle-notes">Notes</button>
    <div class="mk-seg" role="group" aria-label="Theme">${[["system", "System"], ["light", "Light"], ["dark", "Dark"]].map(([id, l]) => `<button type="button" aria-pressed="${M.theme === id}" data-act="mk-theme" data-arg="${id}">${l}</button>`).join("")}</div>
    <a class="mk-btn" href="#design">Design system</a>
  </div>`;
}

/* ---------- Render ---------- */
let lastRoute = null;
let lastDrawnHash = null;    // two questions share a route but not an address: either changing is a new page
let lastOverlay = false;     // a dialog, drawer or palette was showing at the last render
let lastDialogId = null;     // the dialog showing at the last render
let shownAlerts = new Set(); // alerts already on screen: a re-render doesn't announce them again

/* Focus survives a re-render (WCAG 2.4.3). A control is found again by its data-focus-key or id;
   failing those, by what it does (data-act and data-arg, and which of the matching ones it was),
   by its link, or as the page's heading. */
function focusRef(el) {
  if (!el || !el.dataset || el === document.body) return null;
  const nth = (sel) => ({ sel, i: Math.max(0, [...document.querySelectorAll(sel)].indexOf(el)) });
  if (el.dataset.focusKey) return nth(`[data-focus-key="${CSS.escape(el.dataset.focusKey)}"]`);
  if (el.id) return { sel: `#${CSS.escape(el.id)}`, i: 0 };
  if (el.matches("main h1")) return { sel: "main h1", i: 0 };
  if (el.dataset.act) return nth(`[data-act="${CSS.escape(el.dataset.act)}"]${el.dataset.arg !== undefined ? `[data-arg="${CSS.escape(el.dataset.arg)}"]` : ":not([data-arg])"}`);
  if (el.dataset.pa) return nth(`[data-pa="${CSS.escape(el.dataset.pa)}"][data-name="${CSS.escape(el.dataset.name || "")}"]`);
  if (el.dataset.href) return nth(`[data-href="${CSS.escape(el.dataset.href)}"]`);
  if (el.tagName === "SUMMARY" && el.parentElement && el.parentElement.id) return { sel: `#${CSS.escape(el.parentElement.id)} > summary`, i: 0 };
  if (el.getAttribute("href")) return nth(`a[href="${CSS.escape(el.getAttribute("href"))}"]`);
  return null;
}
// The page's heading is found through mainHeading(), which makes it focusable: a page reached
// by an action renders twice (the action, then the address change), and the second render would
// otherwise hand focus to a heading that can't take it, dropping it on the page itself.
const findRef = (ref) => { if (!ref) return null; if (ref.sel === "main h1") return mainHeading(); const all = document.querySelectorAll(ref.sel); return all[ref.i] || all[0] || null; };
/* What opened a dialog, drawer or palette, so closing it puts focus back there. An item chosen
   from a menu counts as the menu's own button: the menu is gone once the item is chosen. */
function openerRef(el) {
  const anchor = el && el.closest && el.closest(".menu") && el.closest(".popover-anchor");
  const trigger = anchor && anchor.querySelector("[aria-haspopup]");
  return focusRef(trigger || el);
}
/* The page's heading, ready to take focus (the place to land when nothing better is left). */
function mainHeading() {
  const h1 = document.querySelector("main h1");
  if (h1) { h1.setAttribute("tabindex", "-1"); h1.classList.add("h1-focus"); }
  return h1;
}

function render() {
  const root = document.getElementById("root");
  // Keep focus (and a text box's caret) and inner scroll positions across a re-render.
  const active = document.activeElement;
  const activeRef = focusRef(active);
  const menuFallback = active && active.closest && active.closest(".menu") ? openerRef(active) : null;
  const caret = active && /^(INPUT|TEXTAREA)$/.test(active.tagName) && typeof active.selectionStart === "number" ? [active.selectionStart, active.selectionEnd] : null;
  const overlay = !!(M.dialog || M.drawer || M.palette);
  if (overlay && !lastOverlay) M.overlayReturn = openerRef(active);
  const scrolls = {};
  root.querySelectorAll("[data-keep-scroll]").forEach((el) => { scrolls[el.dataset.keepScroll] = el.scrollTop; });

  M.route = parseRoute(location.hash);
  const routeChanged = M.route !== lastRoute || location.hash !== lastDrawnHash;
  // A new page folds the assistant's bottom sheet, unless the step that led here asked to show it.
  if (routeChanged) { M.openMenu = null; M.sheetOpen = !!M.sheetOpenNext; M.assistantTab = "conversation"; M.composerError = null; M.writeError = false; }
  // A write's error belongs to the dialog it happened in: another dialog (or none) starts clean.
  const dialogId = M.dialog ? M.dialog.id : null;
  if (dialogId !== lastDialogId) M.writeError = false;
  lastDialogId = dialogId;
  M.sheetOpenNext = false;
  const screen = MK.SCREENS[M.route];
  document.documentElement.toggleAttribute("data-theme", M.theme !== "system");
  if (M.theme !== "system") document.documentElement.setAttribute("data-theme", M.theme);
  // Each view names itself in the browser tab and the screen reader's window list (WCAG 2.4.2).
  document.title = M.route === "design" ? "Design system · STACK authoring mockup" : `${MK.pageName(location.hash)} · STACK authoring`;
  const chrome = screen.bare ? "" : topBar();
  const banner = MK.globalBanner ? MK.globalBanner() : "";
  // The toast region has no live role: it is redrawn with the page, so MK.toast announces each
  // toast once, through the lasting regions outside #root (page.html).
  root.innerHTML = `<a class="skip-link" href="#main" data-act="skip-to" data-arg="main">Skip to the page</a>${MK.hasAssistant && MK.hasAssistant() ? '<a class="skip-link" href="#assistant" data-act="skip-to" data-arg="assistant">Skip to the assistant</a>' : ""}
    ${mockupBar()}
    <div class="app">${chrome}${banner}<main id="main" tabindex="-1">${screen.render()}</main></div>
    ${M.dialog ? (MK.DIALOGS[M.dialog.id] || (() => ""))(M.dialog.arg) : ""}
    ${M.drawer ? MK.drawer(M.drawer) : ""}
    ${M.palette ? MK.palette() : ""}
    <div class="toast-region">${M.toast ? C.toast(M.toast) : ""}</div>`;
  // An alert is announced when it first appears; redrawn unchanged, it is plain text.
  const alerts = new Set();
  root.querySelectorAll('[role="alert"]').forEach((el) => { const t = el.textContent.trim(); if (shownAlerts.has(t)) el.removeAttribute("role"); alerts.add(t); });
  shownAlerts = alerts;
  // MathJax: typeset what is new.
  if (window.MathJax && MathJax.typesetPromise) { try { MathJax.typesetClear([root]); } catch (e) { /* first run */ } MathJax.typesetPromise([root]).catch(() => {}); }
  root.querySelectorAll("[data-keep-scroll]").forEach((el) => {
    if (scrolls[el.dataset.keepScroll] !== undefined && !routeChanged) el.scrollTop = scrolls[el.dataset.keepScroll];
    else el.scrollTop = el.scrollHeight; // a conversation opens at its newest message
  });
  const same = findRef(activeRef);
  const putBack = (el) => {
    if (!el) return;
    el.focus({ preventScroll: true });
    if (caret && el === same) { try { el.setSelectionRange(caret[0], caret[1]); } catch (e) { /* not a text box */ } }
  };
  // Focus: inside an open dialog, drawer or palette; a new view's heading; back to what opened
  // the dialog that just closed; else where it was (or, if that control is gone, its menu's
  // button, the control an action named, the toast's button, the page's heading).
  const box = M.palette ? root.querySelector(".palette") : M.dialog ? root.querySelector('.dialog:not(.palette), [role="alertdialog"]') : M.drawer ? root.querySelector(".drawer") : null;
  if (box) {
    const back = findRef(activeRef);
    const want = M.palette ? box.querySelector("#palette-input")
      : M.dialog ? (box.querySelector("[data-autofocus]") || box.querySelector(".dialog__foot .btn:not([disabled])") || box.querySelector("button"))
        : box.querySelector(".drawer__head .icon-btn");
    putBack(back && box.contains(back) ? back : want);
  } else if (routeChanged && lastRoute !== null) {
    const tabEl = M.focusTab ? document.querySelector(M.focusTab) : null;
    const h1 = tabEl || mainHeading();
    if (h1) h1.focus({ preventScroll: true });
    window.scrollTo(0, 0);
    announce(`${screen.title}`);
    M.overlayReturn = null;
  } else if (lastOverlay) {
    putBack(findRef(M.overlayReturn) || mainHeading());
    M.overlayReturn = null;
  } else if (activeRef || M.focusNext) {
    const named = M.focusNext ? document.querySelector(M.focusNext) : null;
    putBack(named || findRef(activeRef) || findRef(menuFallback) || document.querySelector(".toast .btn") || mainHeading());
  }
  M.focusNext = null;
  M.focusTab = null;
  lastOverlay = overlay;
  lastRoute = M.route;
  lastDrawnHash = location.hash;
  if (screen.after) screen.after();
}
MK.render = render;

/* Announcements for screen-reader users: two lasting regions outside #root (page.html), polite
   and, for errors, assertive. Words asked for within a moment of each other are read together;
   o.replace: these words replace what is waiting (a count that changes as you type). */
const pending = { polite: "", assertive: "" };
const announceTimers = {};
function announce(text, o = {}) {
  const kind = o.assertive ? "assertive" : "polite";
  const live = document.getElementById(kind === "assertive" ? "announce-alert" : "announce");
  if (!live || !text) return;
  if (o.replace) pending[kind] = "";
  if (!pending[kind]) live.textContent = "";
  if (!pending[kind].includes(text)) pending[kind] = pending[kind] ? `${pending[kind]} ${text}` : text;
  clearTimeout(announceTimers[kind]);
  announceTimers[kind] = setTimeout(() => { live.textContent = pending[kind]; pending[kind] = ""; }, 60);
}
MK.announce = announce;

/* ---------- Events ---------- */
document.addEventListener("click", (e) => {
  const actEl = e.target.closest("[data-act]");
  // Clicking outside an open menu closes it.
  if (M.openMenu && !e.target.closest(".popover-anchor") && !(actEl && actEl.dataset.act === "toggle-menu")) {
    M.openMenu = null;
    if (!actEl) { render(); return; }
  }
  if (actEl) {
    const name = actEl.dataset.act;
    if (!name) return;
    if (actEl.dataset.scrim && e.target !== actEl) return; // clicks inside a dialog don't close it
    if (actEl.getAttribute("aria-disabled") === "true") { e.preventDefault(); return; } // working: wait
    const fn = MK.ACTIONS[name];
    if (!fn) return;
    // Choosing an item closes its menu, whatever the item does (a switch in a menu stays open).
    if (actEl.closest(".menu") && name !== "toggle-menu" && !actEl.classList.contains("switch") && !actEl.closest("[data-keep-open]")) M.openMenu = null;
    // A link runs its action and still navigates (the hashchange renders again).
    if (actEl.tagName !== "A") e.preventDefault();
    const rerender = fn(actEl.dataset.arg, actEl, e);
    if (rerender !== false) render();
    return;
  }
  // A tab that opens another page (Questions / Drafts / Requests) keeps focus on itself there,
  // so arrow keys carry on along the tabs (WCAG 2.4.3); render() honours M.focusTab.
  const tab = e.target.closest("[data-href]");
  if (tab) { if (tab.getAttribute("role") === "tab" && tab.id) M.focusTab = `#${CSS.escape(tab.id)}`; MK.go(tab.dataset.href); }
});
document.addEventListener("change", (e) => {
  const el = e.target;
  if (el.dataset.change && MK.ACTIONS[el.dataset.change]) { if (MK.ACTIONS[el.dataset.change](el.value, el) !== false) render(); return; }
  if (el.dataset.pa) { MK.ACTIONS["preview-type"](null, el); }
});
document.addEventListener("input", (e) => {
  const el = e.target;
  if (el.dataset.model) M.form[el.dataset.model] = el.value;
  if (el.dataset.pa && el.tagName === "INPUT" && el.type !== "checkbox" && el.type !== "radio") MK.ACTIONS["preview-type"](null, el);
});
document.addEventListener("keydown", (e) => {
  const key = e.key;
  const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || e.target.isContentEditable;
  if ((e.ctrlKey || e.metaKey) && key.toLowerCase() === "k") { e.preventDefault(); M.palette = !M.palette; if (M.palette) { M.form.palette = ""; M.paletteActive = 0; } render(); return; }
  if ((e.ctrlKey || e.metaKey) && key === ".") { e.preventDefault(); if (MK.ACTIONS["stop-run"]) { MK.ACTIONS["stop-run"](); render(); } return; }
  if (e.altKey && key.toLowerCase() === "j") { e.preventDefault(); MK.ACTIONS["go-run"] && MK.ACTIONS["go-run"](); render(); return; }
  if ((e.ctrlKey || e.metaKey) && key === "Enter" && e.target.dataset.model && e.target.dataset.model.startsWith("composer-")) {
    e.preventDefault(); MK.ACTIONS["send-message"](e.target.dataset.model.replace("composer-", "")); render(); return;
  }
  if (key === "Escape") {
    if (M.palette) { M.palette = false; render(); return; }
    if (M.dialog) { M.dialog = null; render(); return; }
    if (M.drawer) { M.drawer = null; render(); return; }
    if (M.openMenu) { const k = M.openMenu; M.openMenu = null; render(); const b = document.querySelector(`[data-arg="${k}"][aria-haspopup]`); if (b) b.focus(); return; }
    // The editor's chat as a drawer is an overlay too: Escape closes it (what was typed stays in the box).
    // As a column (the other layouts) it stays.
    if (M.route === "editor" && M.edLayout === "drawer" && (M.edChat === "open" || MK.state("editor") === "mixing") && !(M.popped && M.popped.chat) && MK.ACTIONS["ed-chat-close"]) { MK.ACTIONS["ed-chat-close"](); render(); return; }
  }
  // Tabs and radio cards: arrow keys move the selection.
  const group = e.target.closest('[role="tablist"], [role="radiogroup"]');
  if (group && ["ArrowRight", "ArrowLeft", "ArrowDown", "ArrowUp", "Home", "End"].includes(key) && !typing) {
    const items = [...group.querySelectorAll('[role="tab"], [role="radio"]')];
    const i = items.indexOf(e.target);
    if (i < 0) return;
    e.preventDefault();
    const next = key === "Home" ? 0 : key === "End" ? items.length - 1 : (i + (key === "ArrowRight" || key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
    items[next].focus();
    items[next].click();
    const again = document.querySelectorAll(group.getAttribute("role") === "tablist" ? '[role="tab"][aria-selected="true"]' : '[role="radio"][aria-checked="true"]');
    if (again.length) [...again].find((x) => x.textContent === items[next].textContent)?.focus();
    return;
  }
  // Dialogs and drawers keep Tab inside.
  if (key === "Tab" && (M.dialog || M.drawer || M.palette)) {
    const box = document.querySelector(".dialog, .drawer, .palette");
    if (!box) return;
    const f = [...box.querySelectorAll('a[href], button:not([disabled]), input:not([disabled]), select, textarea, [tabindex="0"], [contenteditable="true"]')].filter((x) => x.offsetParent !== null);
    if (!f.length) return;
    // Focus that slipped behind the box comes back to its first control.
    if (!box.contains(document.activeElement)) { e.preventDefault(); f[0].focus(); }
    else if (e.shiftKey && document.activeElement === f[0]) { e.preventDefault(); f[f.length - 1].focus(); }
    else if (!e.shiftKey && document.activeElement === f[f.length - 1]) { e.preventDefault(); f[0].focus(); }
  }
  // Menus: arrow keys move between items.
  const menu = e.target.closest('[role="menu"]');
  if (menu && (key === "ArrowDown" || key === "ArrowUp")) {
    e.preventDefault();
    const items = [...menu.querySelectorAll(".menu__item, .switch")];
    const i = items.indexOf(e.target);
    items[(i + (key === "ArrowDown" ? 1 : -1) + items.length) % items.length].focus();
  }
});
/* Back to the previous page (Michele, 2026-10-05). Every page has its own address, so the
   browser's Back works; this trail mirrors it, so the page's own back link can name the page
   it returns to. Arriving at the trail's last page counts as going back, by either route. */
M.trail = [];
let lastHash = location.hash || "#questions";
window.addEventListener("hashchange", () => {
  const now = location.hash;
  if (M.trail.length && M.trail[M.trail.length - 1] === now) M.trail.pop();
  else if (now !== lastHash) { M.trail.push(lastHash); if (M.trail.length > 30) M.trail.shift(); }
  lastHash = now;
  render();
});
/* A write to GitHub (Add to bank, Save draft, Start working on this, New request, Start planning)
   takes a couple of seconds: show it working, then finish. With the mockup's own switch "make
   GitHub refuse this save" on, it fails instead and M.writeError is set: the dialog or page shows
   what happened, that nothing was lost, and Try again (plan §3.3). */
MK.afterSaving = (finish) => {
  if (M.adding) return false;
  M.adding = true; M.writeError = false;
  setTimeout(() => { M.adding = false; if (M.failWrites) M.writeError = true; else finish(); MK.render(); }, 1800);
  return undefined;
};
/* The parts every write shares, so each one looks and behaves the same:
   problem(what, kept): the error card once GitHub refused it ("We couldn't <what> ... <kept>");
   foot(label, o): the dialog's footer (o.act, o.arg, o.saying while it works, o.loadingLabel);
   failSwitch(): the mockup's own switch, marked as the mockup's (not part of the product). */
MK.write = {
  problem: (what, kept) => M.writeError ? C.errorCard(`We couldn't ${what}: GitHub refused the change.`, `${kept} Try again; if it keeps failing, GitHub may be having trouble.`, "", M.techNames ? "GitHub: HTTP 409 Conflict (illustrative)" : "") : "",
  foot: (label, o) => `${M.adding ? `<span class="muted small grow" role="status">${o.saying}</span>` : ""}${C.btn("Cancel", { act: "close-dialog", disabled: M.adding })}${C.btn(M.writeError ? "Try again" : label, { kind: "primary", act: o.act, arg: o.arg, loading: M.adding, loadingLabel: o.loadingLabel || "Saving…" })}`,
  failSwitch: () => C.note(C.check("mk-fail-writes", "Mockup: make GitHub refuse this save", { checked: M.failWrites, act: "mk-fail-writes" }), { always: true }),
};
MK.ACTIONS["mk-fail-writes"] = () => { M.failWrites = !M.failWrites; M.writeError = false; };
MK.ACTIONS["go-back"] = (arg, el, e) => { e.preventDefault(); history.back(); return false; };

/* ---------- Shared actions ---------- */
Object.assign(MK.ACTIONS, {
  // Opening a menu or a popover puts focus on its first item (or, in a popover, its first control).
  "toggle-menu": (id) => { M.openMenu = M.openMenu === id ? null : id; setTimeout(() => { const box = document.getElementById(`menu-${id}`); const first = box && (box.querySelector(".menu__item, .switch") || box.querySelector("button, a[href]")); if (first) first.focus(); }, 0); },
  "mk-state": (id) => { M.st[screenOf()] = id; if (MK.onState) MK.onState(screenOf(), id); },
  "mk-arrangement": (id) => { M.arrangement = id; MK.store.set("arrangement", id); },
  "mk-theme": (id) => { M.theme = id; MK.store.set("theme", id); },
  "toggle-tech": () => { M.techNames = !M.techNames; MK.store.set("techNames", M.techNames); },
  "toggle-notes": () => { M.notes = !M.notes; MK.store.set("notes2", M.notes); },
  "close-chat": () => { M.chatOpen = false; MK.store.set("chatOpen", false); if (M.st.questions === "concierge") M.st.questions = "normal"; setTimeout(() => document.querySelector('[data-focus-key="chat-open"]')?.focus(), 0); },
  "open-chat": () => { M.chatOpen = true; MK.store.set("chatOpen", true); setTimeout(() => document.getElementById(M.route === "questions" ? "composer-concierge" : "composer-q")?.focus(), 30); },
  "open-drawer": (id) => { M.drawer = id; M.openMenu = null; },
  "close-drawer": () => { M.drawer = null; },
  "open-palette": () => { M.palette = true; M.form.palette = ""; M.paletteActive = 0; },
  "close-dialog": () => { M.dialog = null; },
  "dialog": (id) => { M.dialog = { id }; M.openMenu = null; },
  "toast": (text) => { MK.toast(text); },
  "toast-close": () => { M.toast = null; },
  "switch-bank": (id) => { M.bankId = id; M.openMenu = null; M.selected = {}; M.selecting = false; M.catFilter = ""; M.collapsedCats = {}; MK.go("questions"); },
  "sign-out": () => { M.openMenu = null; MK.go("welcome"); },
  "toggle-sheet": () => { M.sheetOpen = !M.sheetOpen; },
  "skip-to": (id, el, e) => { e.preventDefault(); const t = document.getElementById(id); if (t) { if (!t.hasAttribute("tabindex")) t.setAttribute("tabindex", "-1"); t.focus(); } return false; },
  "assistant-tab": (t) => { M.assistantTab = t; },
  /* From the guide: "route|screen|state" opens a view in a given state. */
  "guide-go": (spec) => {
    const [route, screen, state] = spec.split("|");
    M.drawer = null;
    if (screen && state) { M.st[screen] = state; if (MK.onState) MK.onState(screen, state); }
    MK.go(route);
  },
});
/* A toast: plain by default; o.done adds a tick for a finished save or send, o.tone "error" an alert
   sign. Read out once, as it appears (an error at once). An error stays until dismissed, as a toast
   with a button does; the others go after 6 seconds. */
let toastTimer;
MK.toast = (text, o = {}) => {
  M.toast = { text, ...o };
  clearTimeout(toastTimer);
  announce(text, { assertive: o.tone === "error" });
  if (!o.action && o.tone !== "error") toastTimer = setTimeout(() => { M.toast = null; render(); }, 6000);
};

/* ---------- Start ---------- */
M.techNames = MK.store.get("techNames", false);
M.arrangement = MK.store.get("arrangement", "guided");
M.notes = MK.store.get("notes2", false);
M.chatOpen = MK.store.get("chatOpen", true);
M.previewHidden = MK.store.get("previewHidden", false);
M.theme = MK.store.get("theme", "system");
render();
})();
