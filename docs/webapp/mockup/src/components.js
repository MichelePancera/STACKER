/* components.js: the design system's components. Each returns HTML.
   Screens are built only from these, so a visual change lands in one place.
   Interaction is declared with data attributes the app handles centrally:
     data-act="name" data-arg="value"  -> MK.ACTIONS[name](value)
     href="#route"                     -> navigation (every view has an address) */
"use strict";
(() => {
const { esc, icon, cx } = MK;
const C = (MK.C = {});

/* ---------- Mockup notes (dashed blue boxes; hidden with "Notes" off) ----------
   o.always: a mockup control rather than commentary (a shortcut button), shown even with Notes off. */
C.note = (html, o = {}) => `<aside class="mk-note" ${MK.M.notes || o.always ? "" : "hidden"}>${html}</aside>`;
/* A part of the screen the mockup itself marks as not decided: kind "draft" (a first version
   for Michele to shape) or "guess" (a best guess, flagged). Always shown, Notes on or off.
   o.line: one slim line, label and words side by side (where the flag sits on a busy page). */
C.draftFlag = (kind, html, o = {}) => {
  const word = kind === "guess" ? "Best guess, flagged for Michele" : "Draft for Michele to shape";
  return `<div class="${cx("mk-flag", `mk-flag--${kind === "guess" ? "guess" : "draft"}`, o.line && "mk-flag--line")}" role="note" aria-label="Mockup: ${word}"><span class="mk-flag__label">${icon(kind === "guess" ? "alert" : "edit")}<span>${word}</span></span>${o.line ? `<span>${html}</span>` : html}</div>`;
};

/* ---------- Buttons ----------
   kind: primary (one per view: the next step) | secondary | quiet | danger | stop
   A disabled button always says why, beside it, never only in a tooltip. */
C.btn = (label, o = {}) => {
  const kind = o.kind || "secondary";
  const reasonId = o.reason ? MK.uid("why") : "";
  const attrs = [
    o.act ? `data-act="${esc(o.act)}"` : "",
    o.arg !== undefined ? `data-arg="${esc(o.arg)}"` : "",
    // A button that is working stays focusable (aria-disabled), so focus isn't lost while it works.
    o.disabled && !o.loading ? "disabled" : "",
    o.loading ? 'aria-disabled="true"' : "",
    reasonId ? `aria-describedby="${reasonId}"` : "",
    o.id ? `id="${esc(o.id)}"` : "",
    o.label ? `aria-label="${esc(o.label)}"` : "",
    o.expanded !== undefined ? `aria-expanded="${o.expanded}"` : "",
    o.haspopup ? `aria-haspopup="${o.haspopup}"` : "",
    o.controls ? `aria-controls="${esc(o.controls)}"` : "",
    o.focusKey ? `data-focus-key="${esc(o.focusKey)}"` : "",
    o.title ? `title="${esc(o.title)}"` : "",
  ].filter(Boolean).join(" ");
  const cls = cx("btn", kind !== "secondary" && `btn--${kind}`, o.size && `btn--${o.size}`, o.block && "btn--block", o.loading && "is-loading", o.state && `is-${o.state}`, o.cls);
  const inner = `${o.loading ? '<span class="spinner" aria-hidden="true"></span>' : o.icon ? icon(o.icon) : ""}<span>${o.loading ? esc(o.loadingLabel || label) : esc(label)}</span>${o.kbd ? ` <kbd>${esc(o.kbd)}</kbd>` : ""}`;
  const el = o.href
    ? `<a class="${cls}" href="${esc(o.href)}" ${attrs} ${o.external ? 'target="_blank" rel="noopener"' : ""}>${inner}${o.external ? icon("external") + '<span class="sr-only"> (opens in a new tab)</span>' : ""}</a>`
    : `<button type="button" class="${cls}" ${attrs}>${inner}</button>`;
  return o.reason ? `<span class="row-s">${el}<span class="btn-reason" id="${reasonId}">${esc(o.reason)}</span></span>` : el;
};
C.iconBtn = (iconName, label, o = {}) =>
  `<button type="button" class="icon-btn" aria-label="${esc(label)}" title="${esc(label)}" ${o.act ? `data-act="${o.act}"` : ""} ${o.arg !== undefined ? `data-arg="${esc(o.arg)}"` : ""} ${o.expanded !== undefined ? `aria-expanded="${o.expanded}" aria-haspopup="menu"` : ""} ${o.focusKey ? `data-focus-key="${o.focusKey}"` : ""}>${icon(iconName)}</button>`;
C.link = (label, href, o = {}) => `<a href="${esc(href)}" ${o.act ? `data-act="${o.act}"` : ""} ${o.arg !== undefined ? `data-arg="${esc(o.arg)}"` : ""} ${o.external ? 'target="_blank" rel="noopener"' : ""}>${esc(label)}${o.external ? " " + icon("external") + '<span class="sr-only"> (opens in a new tab)</span>' : ""}</a>`;

/* ---------- Badges: a word and a colour, never colour alone ---------- */
C.badge = (word, tone = "", o = {}) => `<span class="${cx("badge", tone && `badge--${tone}`, o.plain && "badge--plain")}">${esc(word)}</span>`;
/* A question's Moodle tags, as small grey labels (on every row and under a question's title; Michele 2026-10-05). Nothing when it has none. */
C.tags = (tags, o = {}) => !tags || !tags.length ? "" :
  `<span class="${cx("qtags", o.inline && "qtags--inline")}"><span class="sr-only">Tags: </span>${tags.map((t) => `<span class="qtag">${esc(t)}</span>`).join("")}</span>`;
C.versionBadge = (q) => {
  if (q.moodle === "removed") return C.badge("Removed from bank", "", { plain: true });
  if (q.moodle === "only") return C.badge("Not in your bank", "", { plain: true });
  if (q.story && !MK.M.story.addedToBank && !(MK.M.handAdded || {})[q.id]) return C.badge("New · draft", "draft");
  return C.badge(`In your bank · v${q.v || 1}`, "success");
};
/* Moodle states (ui_sync_addendum 2.2): a word each; colour only when it needs you. */
const MOODLE_STATES = {
  in: ["In Moodle", "in"], send: ["To send", "send"], moodle: ["Changed in Moodle", "moodle"], both: ["Changed in both", "both"],
  new: ["New · not in Moodle yet", "send"], only: ["Only in Moodle", "none"], removed: ["Removed · still in Moodle", "none"], unchecked: ["Moodle not checked", "none"],
};
C.moodleState = (state) => {
  const [word, cls] = MOODLE_STATES[state] || MOODLE_STATES.unchecked;
  return `<span class="mstate mstate--${cls}" title="As of the Moodle check 1 min ago">${esc(word)}</span>`;
};
C.workFlag = (personKey, since) => {
  const who = personKey === "you" ? { name: "You", initial: MK.data.user.initial } : MK.data.people[personKey];
  return `<span class="work-flag"><span class="mini-avatar" aria-hidden="true">${esc(who.initial)}</span>${esc(who.name)} ${personKey === "you" ? "are" : "is"} working on it · since ${esc(since)}</span>`;
};

/* ---------- The road: where a question is, on the way it was made (plan 3.3) ----------
   Only the steps that happen on that way (a best guess for the roads other than the AI's, plan 3.7):
   o.made: "ai" (default) Plan, Build, Review | "hand" Write by hand, Check with STACK |
   "quick" Quick change, Check with STACK | "bank" already in the bank, how it was made not recorded.
   Then In your bank, and the bank's real destination as the last step (Moodle is optional, plan §4):
   o.end "moodle" In Moodle | "book" In the book | "both" In Moodle and the book | "" none, so the
   road ends at In your bank (Download for Moodle stays an action, never a step; a best guess).
   current: a step's key (plan, build, review, write, change, check, bank, end; moodle and book mean end). */
const ROADS = {
  ai: [["plan", "Plan"], ["build", "Build"], ["review", "Review"]],
  hand: [["write", "Write by hand"], ["check", "Check with STACK"]],
  quick: [["change", "Quick change"], ["check", "Check with STACK"]],
  bank: [],
};
const ROAD_ENDS = { moodle: "In Moodle", book: "In the book", both: "In Moodle and the book" };
C.road = (current, o = {}) => {
  const end = ROAD_ENDS[o.end] ? o.end : "";
  const all = [...(ROADS[o.made] || ROADS.ai), ["bank", "In your bank"], ...(end ? [["end", ROAD_ENDS[end]]] : [])];
  const steps = all.map(([, name]) => name);
  const keys = all.map(([k]) => k);
  const last = steps.length - 1;
  // A destination asked for on a road without one stops at In your bank.
  const key = ["end", "moodle", "book", "both"].includes(current) ? (end ? "end" : "bank") : current;
  const at = keys.indexOf(key);
  const index = at < 0 ? keys.indexOf("bank") : at;
  const parts = steps.map((name, i) => {
    const state = i < index ? "is-done" : i === index ? "is-current" : "";
    const attention = i === last && o.lastSub && o.lastAttention ? "is-attention" : "";
    const sub = i === last && o.lastSub ? ` <span class="road__sub">· ${esc(o.lastSub)}</span>` : "";
    const line = i < steps.length - 1 ? `<span class="road__line ${i < index ? "is-done" : ""}" aria-hidden="true"></span>` : "";
    return `<li class="road__step ${state} ${attention}" ${i === index ? 'aria-current="step"' : ""}><span class="road__dot" aria-hidden="true"></span>${esc(name)}${sub}<span class="sr-only">${i < index ? " (done)" : i === index ? " (current step)" : " (not yet)"}</span></li>${line}`;
  });
  return `<ol class="road" aria-label="Where this question is">${parts.join("")}</ol>`;
};

/* ---------- Run pill (top bar): one control for whatever runs or waits ----------
   states: working | waiting | stopping | error | review
   o.stop === false: no Stop/End button (the summary pill, when this tab holds no conversation
   and others are live: a Stop there would be ambiguous). o.act / o.arg: what the words do
   (default "go-run": jump to what needs you). */
C.runPill = (o) => {
  const dot = { working: "pulse--live", waiting: "pulse--wait", stopping: "pulse--idle", error: "pulse--error", review: "pulse--wait" }[o.state];
  const stopLabel = o.state === "waiting" || o.state === "review" ? "End" : "Stop";
  const stopTitle = stopLabel === "End" ? "End this conversation. Your draft stays." : "Stop the assistant (Ctrl+.)";
  const stop = o.stop === false || o.state === "stopping" || o.state === "error" ? "" :
    `<button type="button" class="btn btn--stop btn--sm btn--pill" data-act="stop-run" title="${stopTitle}" data-focus-key="pill-stop">${icon("stop")}<span>${stopLabel}</span></button>`;
  return `<div class="run-pill run-pill--${o.state}" role="group" aria-label="The assistant">
    <button type="button" class="run-pill__text" data-act="${esc(o.act || "go-run")}" ${o.arg !== undefined ? `data-arg="${esc(o.arg)}"` : ""} data-focus-key="pill-text"><span class="pulse ${dot}" aria-hidden="true"></span><span class="run-pill__label">${esc(o.label)}</span>${o.time ? `<span class="run-pill__time">${esc(o.time)}</span>` : ""}</button>${stop}</div>`;
};
/* Where a conversation is (My conversations), in words; the dot only repeats them.
   kind: live | stopping | wait | error | ended. o.reason: a line under it (why it stopped). */
C.convState = (o) => {
  const dot = { live: "pulse--live", stopping: "pulse--idle", wait: "pulse--wait", error: "pulse--error" }[o.kind];
  return `<span class="conv-state conv-state--${o.kind}">${dot ? `<span class="pulse ${dot}" aria-hidden="true"></span>` : ""}${o.kind === "error" ? icon("alert") : ""}<span>${esc(o.label)}</span></span>${o.reason ? `<span class="small conv-state__reason">${esc(o.reason)}</span>` : ""}`;
};
C.syncChip = (o) => `<div class="sync-chip" role="group" aria-label="Moodle sync">${icon("sync")}<span>${esc(o.label)}</span>${o.stop ? C.btn("Stop", { kind: "stop", size: "sm", icon: "stop", act: "sync-stop", cls: "btn--pill" }) : o.action ? C.btn(o.action, { kind: "quiet", size: "sm", act: o.act }) : ""}</div>`;

/* ---------- Banners, empty states, skeletons ---------- */
C.banner = (tone, text, actions = "", o = {}) => {
  const ic = { info: "info", warning: "alert", error: "alert", success: "check" }[tone] || "info";
  return `<div class="banner banner--${tone}" ${o.alert ? 'role="alert"' : ""}>${icon(ic)}<div class="banner__text">${text}</div>${actions ? `<div class="btn-group">${actions}</div>` : ""}</div>`;
};
C.empty = (title, text, actions = "", o = {}) =>
  `<div class="${cx("empty", o.center && "empty--center")}">${o.icon ? `<span class="muted">${icon(o.icon)}</span>` : ""}<h2 class="t-h2">${esc(title)}</h2>${text ? `<p class="muted prose">${text}</p>` : ""}${actions ? `<div class="btn-group">${actions}</div>` : ""}</div>`;
C.skeletonRows = (n = 5) => `<div class="qlist" aria-busy="true">${Array.from({ length: n }, (_, i) => `<div class="qrow"><span></span><span class="skel" style="width:${60 + ((i * 17) % 30)}%"></span><span class="skel col-id"></span><span class="skel col-lang"></span><span class="skel col-status"></span><span class="skel col-moodle"></span><span class="skel col-date"></span></div>`).join("")}</div>`;

/* ---------- Form controls ---------- */
/* o.warn: a warning in place of the hint (an icon and words, in the warning colour): not a block, not an alert.
   o.error: the control is marked invalid and described by its hint and the error, so the reason is
   read again whenever it is reached (WCAG 3.3.1), not only once when it appears. */
C.field = (label, control, o = {}) => {
  const hintId = o.hint || o.warn ? MK.uid("hint") : "";
  const errId = o.error ? MK.uid("err") : "";
  const describedBy = [hintId, errId].filter(Boolean).join(" ");
  let ctl = describedBy ? control.replace(/^<(input|textarea|select)/, `<$1 aria-describedby="${describedBy}"`) : control;
  if (errId && !/^<[^>]*aria-invalid/.test(ctl)) ctl = ctl.replace(/^<(input|textarea|select)/, '<$1 aria-invalid="true"');
  const under = o.warn ? `<p class="field-warn" id="${hintId}">${icon("alert")}<span>${o.warn}</span></p>` : o.hint ? `<p class="hint" id="${hintId}">${o.hint}</p>` : "";
  return `<div class="field"><label class="label" ${o.for ? `for="${o.for}"` : ""}>${esc(label)}${o.optional ? ' <span class="muted small">(optional)</span>' : ""}</label>${ctl}${under}${o.error ? `<p class="field-error" id="${errId}" role="alert">${icon("alert")}<span>${esc(o.error)}</span></p>` : ""}</div>`;
};
C.input = (id, o = {}) => `<input class="${cx("input", o.mono && "input--mono", o.size && `input--${o.size}`)}" id="${id}" ${o.type ? `type="${o.type}"` : 'type="text"'} ${o.model ? `data-model="${o.model}"` : ""} value="${esc(o.value ?? (o.model ? MK.M.form[o.model] ?? "" : ""))}" ${o.placeholder ? `placeholder="${esc(o.placeholder)}"` : ""} ${o.invalid ? 'aria-invalid="true"' : ""} ${o.describedby ? `aria-describedby="${esc(o.describedby)}"` : ""} ${o.disabled ? "disabled" : ""} ${o.label ? `aria-label="${esc(o.label)}"` : ""} autocomplete="off" spellcheck="false">`;
C.textarea = (id, o = {}) => `<textarea class="${cx("textarea", o.mono && "textarea--mono")}" id="${id}" ${o.model ? `data-model="${o.model}"` : ""} ${o.placeholder ? `placeholder="${esc(o.placeholder)}"` : ""} ${o.rows ? `rows="${o.rows}"` : ""} ${o.invalid ? 'aria-invalid="true"' : ""} ${o.describedby ? `aria-describedby="${esc(o.describedby)}"` : ""} ${o.disabled ? "disabled" : ""} ${o.label ? `aria-label="${esc(o.label)}"` : ""}>${esc(o.value ?? (o.model ? MK.M.form[o.model] ?? "" : ""))}</textarea>`;
/* An option is a value, or [value, label], or [value, label, { disabled: true }] (shown, not choosable). */
C.select = (id, options, o = {}) => `<select class="${cx("select", o.size && "input--sm")}" id="${id}" ${o.label ? `aria-label="${esc(o.label)}"` : ""} ${o.act ? `data-change="${o.act}"` : ""} ${o.disabled ? "disabled" : ""}>${options.map((opt) => { const [v, l, x] = Array.isArray(opt) ? opt : [opt, opt]; return `<option value="${esc(v)}" ${String(v) === String(o.value) ? "selected" : ""} ${x && x.disabled ? "disabled" : ""}>${esc(l)}</option>`; }).join("")}</select>`;
C.langSelect = (id, o = {}) => `<select class="${cx("select", o.size && "input--sm")}" id="${id}" ${o.label ? `aria-label="${esc(o.label)}"` : ""}>${o.all ? `<option value="">${esc(o.all)}</option>` : ""}${MK.LANGS.map(([c, n]) => `<option value="${c}" lang="${c}" ${c === o.value ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>`;
C.langChecks = (name, legend, checked = ["en"]) => `<fieldset class="lang-checks"><legend class="sr-only">${esc(legend)}</legend>${MK.LANGS.map(([c, n]) => `<label class="check"><input type="checkbox" name="${name}" value="${c}" ${checked.includes(c) ? "checked" : ""}><span lang="${c}">${esc(n)}</span></label>`).join("")}</fieldset>`;
MK.pageName = (hash) => {
  const h = (hash || "").replace(/^#/, "") || "questions";
  let m;
  if ((m = /^q-(\w+)$/.exec(h))) return (MK.q(m[1]) || {}).title || "The question";
  if (/^edit-/.test(h)) return "The editor";
  if (/^versions-/.test(h)) return "Versions";
  if ((m = /^request-(\d+)$/.exec(h))) return `Request #${m[1]}`;
  if ((m = /^settings-(\w+)$/.exec(h))) return `Settings: ${({ ai: "AI keys", assistant: "Assistants", defaults: "Question defaults", banks: "Banks", moodle: "Moodle", display: "Display", workspace: "Display", language: "Language", account: "Account" })[m[1]] || "Settings"}`;
  return (MK.SCREENS[h] || MK.SCREENS.questions).title;
};
/* The page's back link (plan §10.2b): it names the page you came from and goes back through the
   same history, or the page's parent when you arrived directly. o.verb: a word of its own on screen
   ("Done editing", "Cancel"), still naming where it goes for screen readers. o.act: an action that
   runs first (the editor asks about unsaved edits) and then goes back itself. */
C.back = (fallbackHref, fallbackLabel, o = {}) => {
  const trail = MK.M.trail || [];
  const prev = trail[trail.length - 1];
  const hasPrev = prev && prev !== location.hash;
  const [href, label] = hasPrev ? [prev, MK.pageName(prev)] : [fallbackHref, fallbackLabel];
  const short = label.length > 48 ? label.slice(0, 46) + "…" : label;
  const act = o.act ? `data-act="${esc(o.act)}"` : hasPrev ? 'data-act="go-back"' : "";
  return `<a class="back-link" href="${esc(href)}" ${act} aria-label="${o.verb ? `${esc(o.verb)}, back to ${esc(label)}` : `Back to ${esc(label)}`}">${icon("chev-left")}${esc(o.verb || short)}</a>`;
};
/* Leave a page the way its back link would: back through the history, else to its parent. */
MK.goBack = (fallback) => {
  const trail = MK.M.trail || [];
  const prev = trail[trail.length - 1];
  if (prev && prev !== location.hash) history.back(); else MK.go(fallback.replace(/^#/, ""));
};
C.check = (id, label, o = {}) => `<label class="check" for="${id}"><input type="checkbox" id="${id}" ${o.checked ? "checked" : ""} ${o.act ? `data-act="${o.act}"` : ""} ${o.arg !== undefined ? `data-arg="${esc(o.arg)}"` : ""}><span>${label}</span></label>`;
/* o.label: the switch's accessible name when its visible word is only "On"/"Off". */
C.switch = (label, on, o = {}) => `<button type="button" class="switch" role="switch" aria-checked="${on}" ${o.label ? `aria-label="${esc(o.label)}"` : ""} ${o.act ? `data-act="${o.act}"` : ""} ${o.focusKey ? `data-focus-key="${o.focusKey}"` : ""}><span class="switch__track" aria-hidden="true"></span><span>${esc(label)}</span></button>`;
/* Radio cards: role=radiogroup with arrow-key support (app.js). */
C.choiceCards = (name, items, value, o = {}) => `<div class="choice-cards" role="radiogroup" aria-label="${esc(o.label || name)}">${items.map((it) => `<button type="button" class="choice" role="radio" aria-checked="${it.id === value}" tabindex="${it.id === value ? 0 : -1}" data-act="${o.act}" data-arg="${esc(it.id)}"><span class="choice__title"><span class="radio-dot" aria-hidden="true"></span>${esc(it.title)}</span>${it.text ? `<span class="muted small">${it.text}</span>` : ""}</button>`).join("")}</div>`;

/* ---------- Tabs (role=tablist, arrow keys in app.js) ---------- */
C.tabs = (label, items, current, o = {}) => `<div class="tabs" role="tablist" aria-label="${esc(label)}">${items.map((it) => `<button type="button" role="tab" class="tab" id="tab-${it.id}" aria-selected="${it.id === current}" tabindex="${it.id === current ? 0 : -1}" ${o.act ? `data-act="${o.act}" data-arg="${it.id}"` : ""} ${it.href ? `data-href="${it.href}"` : ""} ${o.panel ? `aria-controls="${o.panel}"` : ""}>${esc(it.label)}${it.count !== undefined ? ` <span class="tab__count">${it.count}</span>` : ""}</button>`).join("")}</div>`;
C.seg = (label, items, current, act) => `<div class="seg" role="group" aria-label="${esc(label)}">${items.map(([id, text]) => `<button type="button" aria-pressed="${id === current}" data-act="${act}" data-arg="${id}">${esc(text)}</button>`).join("")}</div>`;

/* ---------- Menus and dialogs ---------- */
C.menu = (id, items, o = {}) => MK.M.openMenu !== id ? "" :
  `<div class="${cx("menu", o.right && "menu--right")}" role="menu" id="menu-${id}" ${o.cls ? `data-cls="${o.cls}"` : ""}>${items.map((it) => {
    if (it === "sep") return '<div class="menu__sep" role="separator"></div>';
    if (it.label && !it.act && !it.href) return `<div class="menu__label eyebrow">${esc(it.label)}</div>`;
    if (it.html) return it.html;
    const inner = `${it.icon ? icon(it.icon) : ""}<span class="grow">${esc(it.text)}</span>${it.hint ? `<span class="muted small"><span class="sr-only">, </span>${esc(it.hint)}</span>` : ""}`;
    return it.href ? `<a role="menuitem" class="menu__item ${it.danger ? "menu__danger" : ""}" href="${it.href}" ${it.act ? `data-act="${it.act}"` : ""} ${it.arg !== undefined ? `data-arg="${esc(it.arg)}"` : ""} ${it.external ? 'target="_blank" rel="noopener"' : ""}>${inner}</a>`
      : `<button type="button" role="${it.checked !== undefined ? "menuitemcheckbox" : "menuitem"}" ${it.checked !== undefined ? `aria-checked="${it.checked}"` : ""} class="menu__item ${it.danger ? "menu__danger" : ""}" data-act="${it.act}" ${it.arg !== undefined ? `data-arg="${esc(it.arg)}"` : ""} ${it.disabled ? "disabled" : ""}>${inner}</button>`;
  }).join("")}</div>`;
C.dialog = (title, body, foot, o = {}) => `<div class="scrim" data-act="${o.blocking ? "" : "close-dialog"}" data-scrim="1"><div class="${cx("dialog", o.wide && "dialog--wide")}" role="${o.alert ? "alertdialog" : "dialog"}" aria-modal="true" aria-labelledby="dlg-title" ${o.describe ? 'aria-describedby="dlg-desc"' : ""}>
  <div class="dialog__head"><h2 class="t-h2" id="dlg-title">${esc(title)}</h2>${C.iconBtn("x", "Close", { act: "close-dialog" })}</div>
  <div class="dialog__body" ${o.describe ? 'id="dlg-desc"' : ""}>${body}</div>${foot ? `<div class="dialog__foot">${foot}</div>` : ""}</div></div>`;

/* ---------- Agents in the conversation ---------- */
const AGENTS = { concierge: ["C", "Concierge", "finds your way around your bank"], planner: ["P", "Planner", "plans the question with you and reviews every draft"], author: ["A", "AI author", "writes the question"], you: ["", "You", ""] };
C.monogram = (who) => `<span class="monogram monogram--${who}" aria-hidden="true">${who === "you" ? esc(MK.data.user.initial) : AGENTS[who][0]}</span>`;
C.agentName = (who) => AGENTS[who][1];
C.msgAgent = (who, html, o = {}) => `<div class="msg">${C.monogram(who)}<div class="msg__main"><div class="msg__name" title="${esc(AGENTS[who][1])}: ${esc(AGENTS[who][2])}">${AGENTS[who][1]} <span class="ai-tag" title="Written by an AI model">AI</span>${o.time ? `<span class="msg__role">${esc(o.time)}</span>` : ""}</div>${o.thought ? C.thinking(o.thought, o.thoughtText) : ""}${o.live ? C.thinkingLive(who, o.live) : ""}${html ? `<div class="msg__text">${html}</div>` : ""}</div></div>`;
C.msgYou = (html, o = {}) => `<div class="msg msg--you"><div class="msg__main">${o.context ? `<span class="msg__context">${esc(o.context)}</span>` : ""}<div class="msg__bubble msg__text">${html}</div></div>${C.monogram("you")}</div>`;
C.statusLine = (text, ic = "check") => `<p class="status-line">${icon(ic)}<span>${text}</span></p>`;
C.handoff = (text) => `<p class="handoff">${text}</p>`;
/* Finished thinking folds to one line and opens in full; it stays in the transcript. */
C.thinking = (seconds, text) => `<details class="thinking"><summary>Thought for ${esc(seconds)}</summary><div class="thinking__text">${esc(text || "")}</div></details>`;
/* Live thinking: a fixed-height box that follows the newest line. Not announced line by line. */
C.thinkingLive = (who, lines) => `<div><div class="thinking-live__label"><span class="pulse pulse--live" aria-hidden="true"></span>${esc(AGENTS[who][1])} is thinking…</div><div class="thinking-live" aria-live="off">${lines.map((l) => `<div>${esc(l)}</div>`).join("")}</div></div>`;
/* A card in the conversation: PLAN, BUILD 1, REVIEW OF DRAFT 1 ... */
C.kindCard = (kind, body, o = {}) => `<section class="${cx("card-kind", o.live && "card-kind--live", o.quiet && "card-kind--quiet")}" aria-label="${esc(o.aria || kind)}"><div class="card-kind__head"><span class="eyebrow">${esc(kind)}</span>${o.right || ""}</div><div class="card-kind__body">${body}</div></section>`;
/* o.id: so a field the error is about can point at it (aria-describedby). */
C.errorCard = (title, safe, actions, details, o = {}) => `<div class="err-card" role="alert" ${o.id ? `id="${esc(o.id)}"` : ""}><p class="err-card__title">${icon("alert")}<span>${esc(title)}</span></p>${safe ? `<p>${safe}</p>` : ""}${actions ? `<div class="btn-group">${actions}</div>` : ""}${details ? `<details class="thinking"><summary>Technical details</summary><div class="thinking__text">${esc(details)}</div></details>` : ""}</div>`;

/* ---------- Files and screenshots on a message (Michele 2026-10-05) ----------
   The paperclip opens the file picker; a screenshot can also be pasted (Ctrl+V)
   or dropped on the box. From Materials sits beside it when this bank has a file
   ready (one view, decision 45). The files stay in this browser: the mockup sends nothing. */
C.fileChips = () => [
  ...MK.M.chatFiles.map((f, i) => `<span class="chip chip--file" title="${esc(f.name)} goes with your next message">${f.kind === "image" && f.url ? `<img class="chip__thumb" src="${f.url}" alt="">` : icon("file")}<span class="chip__text">${esc(f.name)}</span><button type="button" class="chip__x" aria-label="Remove ${esc(f.name)}" data-act="drop-chat-file" data-arg="${i}">${icon("x")}</button></span>`),
  ...(MK.M.attached ? [`<span class="chip chip--file" title="The assistant reads this with your next message">${icon("book")}<span class="chip__text">${esc(MK.M.attached.name)}${MK.M.attached.part ? ` · ${esc(MK.M.attached.part)}` : ""}</span><button type="button" class="chip__x" aria-label="Remove the file" data-act="drop-file">${icon("x")}</button></span>`] : []),
].join("");
C.attachButtons = (key) => `<input type="file" id="file-${key}" class="sr-only" tabindex="-1" aria-hidden="true" multiple accept="image/*,.pdf,.tex,.md,.txt" data-files="${key}">
  ${C.btn("", { kind: "quiet", size: "sm", icon: "clip", act: "pick-files", arg: key, label: "Attach a file or screenshot", title: "Attach a file or screenshot. You can also paste or drop one here.", cls: "btn--icon" })}${MK.materialsHere().some((m) => m.state === "ready") ? C.btn("", { kind: "quiet", size: "sm", icon: "book", act: "attach-material", label: "Attach from your materials", title: "Attach from your materials: the assistant reads the file, or the part you name, with your next message.", cls: "btn--icon" }) : ""}`;

/* ---------- The composer ----------
   Enter is a new line, Ctrl+Enter sends. While anything runs, Send becomes Stop.
   Only the box, the paperclip (and From Materials when the bank has a file ready)
   and Send (Michele 2026-10-05: "too much text"); no starters and no captions
   (one view, decision 45). */
C.composer = (o = {}) => {
  if (o.locked) {
    return `<div class="composer__locked">${o.locked}</div>`;
  }
  const working = o.working;
  const picked = MK.M.form.reqPicked || {};

  // Open requests about the question in view: a ticked one travels with the message (the tick is the only marker).
  const requests = o.requests && o.requests.length ? `<fieldset class="composer__requests"><legend class="small"><b>${o.requests.length === 1 ? "A request is" : `${o.requests.length} requests are`} open about this question</b></legend>${o.requests.map((r) => `<label class="check small"><input type="checkbox" data-act="pick-request" data-arg="${r.n}" ${picked[r.n] ? "checked" : ""}><span>#${r.n} ${esc(r.title)}${r.who ? ` <span class="muted">· ${esc(r.who.by === "you" ? "you are" : MK.data.people[r.who.by].name + " is")} on it</span>` : ""}</span></label>`).join("")}</fieldset>` : "";
  const looking = o.looking ? `<span class="chip" title="This travels with your next message"><span class="muted small">Looking at:</span><span class="chip__text">${esc(o.looking)}</span><button type="button" class="chip__x" aria-label="Don't send what I'm looking at" data-act="drop-looking">${icon("x")}</button></span>` : "";
  const files = C.fileChips();
  const riders = looking || files ? `<div class="row-s">${looking}${files}</div>` : "";
  const key = o.key || "main";
  const empty = MK.M.composerError === key;
  const send = working ? C.btn("Stop", { kind: "stop", size: "sm", icon: "stop", act: o.stopAct || "stop-run", focusKey: "composer-stop" }) : C.btn(o.sendLabel || "Send", { kind: o.sendPrimary ? "primary" : "secondary", size: "sm", act: o.sendAct || "send-message", arg: o.key || "main", focusKey: "composer-send", title: "Send (Ctrl+Enter)" });
  return `<div class="composer" data-drop="${o.key || "main"}">${requests}${riders}
    <div class="composer__box"><label class="sr-only" for="composer-${o.key || "main"}">${esc(o.label || "Message to the assistant")}</label>
      ${C.textarea(`composer-${key}`, { model: `composer-${key}`, placeholder: o.placeholder || "Ask for a change…", rows: 3, invalid: empty, describedby: empty ? `composer-err-${key}` : "" })}</div>
    ${empty ? `<p class="field-error" id="composer-err-${key}" role="alert">${icon("alert")}<span>Type a message first. Nothing was sent.</span></p>` : ""}
    <div class="composer__row"><div class="row-s">${C.attachButtons(o.key || "main")}</div>
      <div class="row-s">${send}</div></div></div>`;
};

/* ---------- The assistant panel (Concierge on Questions, Planner on a question) ----------
   o.close: the action that closes the panel (an × in its header).
   The Conversation/Activity tabs appear only when the conversation has an activity
   log (plan, build, review). Models and effort live in Settings → Assistants (decision 45).
   o.inset: it sits in a column or drawer of its own (the editor), so it never folds into the bottom sheet.
   o.peek: a few words shown in the folded bottom sheet (below 1200 px), so a conversation that
   needs you is seen without opening it (one opened from My conversations: ended, stopped, moved). */
C.assistant = (o) => {
  const who = o.who || "planner";
  const tabs = o.activity ? `<div class="tabs assistant__tabs" role="tablist" aria-label="Assistant views">${["conversation", "activity"].map((t) => `<button type="button" role="tab" class="tab" aria-selected="${MK.M.assistantTab === t}" tabindex="${MK.M.assistantTab === t ? 0 : -1}" data-act="assistant-tab" data-arg="${t}" aria-controls="assistant-body">${t === "conversation" ? "Conversation" : "Activity"}</button>`).join("")}</div>` : "";
  const whoHtml = `<span class="assistant__who" title="${esc(AGENTS[who][1])}: ${esc(AGENTS[who][2])}">${C.monogram(who)}<b>${C.agentName(who)}</b></span>`;
  const close = o.close ? C.iconBtn("x", "Close the chat", { act: o.close, focusKey: "chat-close" }) : "";
  const peek = o.peek ? `<span class="assistant__peek small">${icon(o.peek.icon || "chat")}<span>${esc(o.peek.text)}</span></span>` : "";
  const header = `<div class="assistant__head">${whoHtml}${peek}
      <div class="row-s assistant__head-right">${tabs}${o.extra || ""}<button type="button" class="icon-btn sheet-toggle" data-act="toggle-sheet" aria-expanded="${MK.M.sheetOpen}" aria-label="${MK.M.sheetOpen ? "Close the assistant" : "Open the assistant"}">${icon(MK.M.sheetOpen ? "chev-down" : "chat")}</button>${close}</div></div>`;
  const bodyHtml = MK.M.assistantTab === "activity" && o.activity ? o.activity : o.body;
  return `<aside class="${cx("assistant", o.wide && "assistant--wide", o.inset && "assistant--inset", MK.M.sheetOpen && "is-open")}" id="assistant" aria-label="Assistant: ${C.agentName(who)}" tabindex="-1">
    ${header}<div class="assistant__body" id="assistant-body" role="${tabs ? "tabpanel" : "region"}" tabindex="0" aria-label="${tabs && MK.M.assistantTab === "activity" ? "Activity" : "Conversation"}" data-keep-scroll="assistant"><div class="assistant__log" role="log" aria-label="Messages">${bodyHtml}</div></div>
    ${o.pinned ? `<div class="assistant__pinned" tabindex="0" role="region" aria-label="What is running now">${o.pinned}</div>` : ""}
    <div class="assistant__foot">${o.foot ?? C.composer(o.composer || {})}</div></aside>`;
};

C.activity = (rows) => rows.length ? `<table class="activity"><caption class="sr-only">What the assistant did, with times</caption><tbody>${rows.map(([t, who, what]) => `<tr><td>${esc(t)}</td><td>${esc(who)}</td><td>${what}</td></tr>`).join("")}</tbody></table>` : `<p class="muted small">Nothing has happened in this conversation yet.</p>`;

/* ---------- Marks to confirm (review) ---------- */
C.markCard = (o) => {
  const state = o.answer;
  let footer;
  if (state === "yes") footer = `<p class="row-s"><span class="ok">${icon("check")}</span> You kept STACK's mark. This test now expects ${esc(o.stackGave)}. ${C.btn("Undo", { kind: "quiet", size: "sm", act: "mark", arg: "reset" })}</p>`;
  else if (state === "no") footer = `<p>This goes back to the AI author: <i>${esc(o.fixText)}</i></p><div class="btn-group">${C.btn("Undo", { kind: "quiet", size: "sm", act: "mark", arg: "reset" })}</div>`;
  else footer = `<p class="small"><b>Is STACK's mark what you want?</b></p><div class="btn-group">${C.btn(o.yesLabel, { act: "mark", arg: "yes" })}${C.btn("No, fix it", { act: "mark", arg: "no" })}</div><p class="small">${C.link("Try it in the preview", "#review", { act: "try-answer", arg: o.tryAnswer })}</p>`;
  return `<div class="${cx("mark-card", state === "yes" && "is-yes", state === "no" && "is-no")}"><p>${o.situation}</p>
    <dl class="mark-compare"><dt>You planned</dt><dd>${esc(o.planned)}</dd><dt>STACK gave</dt><dd>${esc(o.stackGave)}</dd></dl>${footer}</div>`;
};

/* ---------- The student preview ----------
   STACK renders the question; the mockup swaps STACK's [[input]] /
   [[validation]] / [[feedback]] placeholders for widgets, as the real
   preview does. Marks come from MK.samples' measured grades only. */
C.preview = (key, o = {}) => {
  const sample = MK.samples[key];
  const lang = sample.render[MK.M.previewLang] ? MK.M.previewLang : sample.render.en ? "en" : Object.keys(sample.render)[0];
  const r = sample.render[lang];
  const pk = o.pk || key;
  const typed = MK.M.previewAnswers[pk] || {};
  const result = MK.M.previewResult[pk];
  if (o.state === "loading") {
    return C.previewFrame(key, `<div class="stack-s" aria-busy="true"><p class="muted small">Preparing the question…</p><span class="skel" style="width:80%"></span><span class="skel" style="width:60%"></span><span class="skel" style="width:70%"></span></div>`, o);
  }
  if (o.state === "waking") {
    return C.previewFrame(key, `<div class="stack-s" role="status" aria-busy="true"><p class="row-s"><span class="spinner" aria-hidden="true"></span><b>STACK is starting up</b></p><p class="muted small">The first preview after a quiet spell takes about 6 seconds. The next ones are quick.</p><span class="skel" style="width:80%"></span><span class="skel" style="width:60%"></span></div>`, o);
  }
  if (o.state === "error") {
    // o.currentVersion: the broken one IS the bank's current version, so nothing stands safe behind it;
    // otherwise (a draft, an older version) the bank's current version is untouched.
    const said = o.currentVersion
      ? `Version ${o.currentVersion}, your bank's current version, doesn't build in STACK, so it can't be tried here, and it would fail wherever the bank sends it. Nothing has been lost or changed. STACK says: <code>${esc(o.error)}</code>.`
      : `STACK says: <code>${esc(o.error)}</code>. Nothing is lost: the bank's current version is unchanged.`;
    return C.previewFrame(key, C.errorCard("This version can't be shown.", said,`${C.btn("Ask the AI author to fix it", { act: "ask-ai", arg: "fix" })}${C.btn("Edit it myself", { href: `#edit-${o.qid || "u0908"}` })}`), o);
  }
  if (o.state === "down") {
    return C.previewFrame(key, C.errorCard("STACK, the question engine, isn't answering right now, so we can't show the question.", "Your questions are safe. We'll try again by ourselves.", C.btn("Try now", { act: "stack-retry" })), o);
  }
  let html = r.html;
  // Parsons: STACK draws it in a sandboxed frame; the mockup shows its blocks still.
  html = html.replace(/<div style="width:100%;height:400px;" id="stack-iframe-holder-\d+"><\/div>/, C.parsonsStill(sample));
  html = html.replace(/<p style="display:none">\[\[input:ans1\]\][^<]*<\/p>/, "");
  html = html.replace(/\[\[input:(\w+)\]\]/g, (_, name) => C.stackInput(pk, name, r.inputs[name], typed[name], o));
  html = html.replace(/\[\[validation:(\w+)\]\]/g, (_, name) => C.stackValidation(name, r.inputs[name], typed[name]));
  html = html.replace(/\[\[feedback:(\w+)\]\]/g, (_, prt) => result && result.prts && result.prts[prt] ? C.stackFeedback(result.prts[prt]) : "");
  if (!/\[\[feedback:/.test(r.html) && result && result.prts) html += Object.values(result.prts).map(C.stackFeedback).join("");
  const outcome = result ? (result.unknown
    ? `<div class="stack-fb"><p class="small"><b>The mockup can't mark this answer.</b> It only shows marks measured on STACK beforehand${result.none ? "; none were measured for this question. The real app sends your answer to STACK." : `. Try: ${result.known.map((k) => `<code>${esc(k)}</code>`).join(", ")}.`}</p></div>`
    : `<p class="row"><b>Mark ${result.total.toFixed(2)} out of 1.00</b>${C.badge(result.total >= 1 ? "Correct" : result.total > 0 ? "Partially correct" : "Incorrect", result.total >= 1 ? "success" : result.total > 0 ? "warning" : "danger")}</p>`) : "";
  // o.reader: a book's page (PreTeXt's own STACK block) has the question, one submit button and the
  // mark; no variant picker, no fill-in, no reset. Its "Show new example question" sits below it.
  const body = `<div class="que" lang="${lang}">${html}</div>
    <div class="check-row">${C.btn(o.reader ? "Submit Answers" : "Check", { act: "preview-check", arg: pk, disabled: o.readOnly })}${outcome}</div>
    ${o.reader ? "" : `<div class="row-s small">${C.btn("Fill in correct answers", { kind: "quiet", size: "sm", act: "preview-fill", arg: pk, disabled: o.readOnly })}${C.btn("Start again", { kind: "quiet", size: "sm", act: "preview-reset", arg: pk, disabled: o.readOnly })}</div>`}`;
  return C.previewFrame(key, body, o);
};
C.previewFrame = (key, body, o = {}) => {
  const sample = MK.samples[key];
  const langs = Object.keys(sample.render);
  const variant = `<label class="row-s small">Variant ${C.select(`variant-${key}`, [[sample.seed, `${sample.seed}`]], { value: sample.seed, size: "sm", label: "Variant", act: "variant" })}</label>`;
  const langSel = langs.length > 1 ? `<label class="row-s small">Language ${C.select(`lang-${key}`, langs.map((l) => [l, l === "en" ? "English" : "Italiano"]), { value: MK.M.previewLang, size: "sm", label: "Language of the question", act: "preview-lang" })}</label>` : "";
  if (o.reader) return `<section class="preview-frame preview-frame--reader light-island" aria-label="${esc(o.label || "The question, as readers see it")}"><div class="preview-frame__body">${body}</div></section>`;
  return `<section class="preview-frame light-island" aria-label="${esc(o.label || "Try it as a student")}">
    <div class="preview-frame__bar"><span class="eyebrow">${esc(o.title || "Try it as a student")}</span><div class="row">${variant}${C.btn("New variant", { kind: "quiet", size: "sm", icon: "refresh", act: "toast", arg: "In the mockup each question has one variant, rendered on STACK." })}${langSel}${o.popAct ? C.iconBtn("external", "Open the preview in its own window", { act: o.popAct, arg: "preview" }) : ""}${o.hideAct ? C.btn("Hide", { kind: "quiet", size: "sm", icon: "eye", act: o.hideAct, label: "Hide the preview", focusKey: "preview-hide" }) : ""}</div></div>
    <div class="preview-frame__body ${o.dim ? "is-dim" : ""}">${o.banner || ""}${body}</div></section>`;
};
C.stackInput = (pk, name, info, value, o) => {
  const opts = info && info.options;
  const disabled = o.readOnly ? "disabled" : "";
  const sample = info && info.sample ? info.sample : {};
  if (opts && Object.keys(sample).some((k) => /^_\d+$/.test(k))) {
    // checkbox
    return `<div class="mcq" role="group" aria-label="Choices for ${name}">${Object.entries(opts).map(([v, label]) => `<label><input type="checkbox" aria-label="${esc(C.plainMaths(label))}" data-pa="${pk}" data-name="${name}_${v}" value="${v}" ${value && value[v] ? "checked" : ""} ${disabled}><span>${label}</span></label>`).join("")}</div>`;
  }
  if (opts && opts[""] !== undefined) {
    // dropdown
    const ordered = [["", opts[""]], ...Object.entries(opts).filter(([v]) => v !== "")];
    return `<select class="select" style="width:auto;max-width:100%" data-pa="${pk}" data-name="${name}" aria-label="Answer ${name}" ${disabled}>${ordered.map(([v, label]) => `<option value="${v}" ${String(value) === v ? "selected" : ""}>${v === "" ? "(Choose)" : label.replace(/\\\\?\(|\\\\?\)/g, "")}</option>`).join("")}</select>`;
  }
  if (opts) {
    // radio
    return `<div class="mcq" role="radiogroup" aria-label="Choices for ${name}">${Object.entries(opts).filter(([v]) => v !== "").map(([v, label]) => `<label><input type="radio" aria-label="${esc(C.plainMaths(label))}" name="${pk}-${name}" data-pa="${pk}" data-name="${name}" value="${v}" ${String(value) === v ? "checked" : ""} ${disabled}><span>${label}</span></label>`).join("")}</div>`;
  }
  const cells = Object.keys(sample).filter((k) => k.startsWith("_sub_"));
  if (cells.length) {
    const rows = 1 + Math.max(...cells.map((k) => +k.split("_")[2]));
    const cols = 1 + Math.max(...cells.map((k) => +k.split("_")[3]));
    let grid = "";
    for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) grid += `<input data-pa="${pk}" data-name="${name}_sub_${r}_${c}" value="${esc((value || {})[`${r}_${c}`] ?? "")}" aria-label="${name}, row ${r + 1}, column ${c + 1}" ${disabled} autocomplete="off" spellcheck="false">`;
    return `<span class="matrix-input" style="grid-template-columns:repeat(${cols}, auto)" role="group" aria-label="Matrix answer ${name}, ${rows} rows by ${cols} columns">${grid}</span>`;
  }
  return `<input class="stackinput ${name === "ans1" ? "stackinput--wide" : ""}" data-pa="${pk}" data-name="${name}" value="${esc(value ?? "")}" aria-label="Answer ${name}" autocomplete="off" spellcheck="false" ${disabled}>`;
};
/* A label's text without TeX, for screen readers: \(\mathbb{Q}\) -> Q. */
C.plainMaths = (label) => String(label).replace(/\\mathbb\{(\w)\}/g, "$1").replace(/\\[()[\]]/g, "").replace(/\\[a-zA-Z]+/g, "").replace(/[{}$]/g, "").trim();
C.stackValidation = (name, info, value) => {
  if (!value || typeof value !== "string" || (info && info.options)) return "";
  return `<div class="stack-validation" aria-live="polite">Your last answer was interpreted as: <code>${esc(value)}</code></div>`;
};
C.stackFeedback = (f) => {
  const cls = { correct: "correct", partiallycorrect: "partial", incorrect: "incorrect" }[f.verdict] || "partial";
  const ic = { correct: "check", partial: "info", incorrect: "x" }[cls];
  return `<div class="stack-fb stack-fb--${cls}"><p class="stack-fb__verdict">${icon(ic)}${esc(f.verdictText)}</p>${f.feedback ? `<div>${f.feedback}</div>` : ""}</div>`;
};
C.parsonsStill = (sample) => {
  const vars = (sample.fields.find((f) => f.label === "QUESTIONVARIABLES") || {}).body || "";
  const blocks = [...vars.matchAll(/\["(block\d+)",\s*castext\("([\s\S]*?)"\)\s*\]/g)].map((m) => {
    const en = /\[\[lang code='en'\]\]([\s\S]*?)\[\[\/lang\]\]/.exec(m[2]);
    return (en ? en[1] : m[2]).trim().replace(/\\\\/g, "\\");
  });
  if (!blocks.length) return `<div class="stack-validation small">A drag-and-drop proof (Parsons). STACK draws it in its own frame, which the mockup can't show; the real preview does.</div>`;
  return `<div class="parsons"><div class="parsons__col" role="group" aria-label="Your proof (drag blocks here)"><span class="muted small">Your proof</span></div><div class="parsons__col" role="group" aria-label="Blocks">${blocks.map((b) => `<div class="parsons__block">${b}</div>`).join("")}</div></div><p class="muted small">STACK draws this drag-and-drop proof in its own frame; the mockup shows its blocks, in the file's order.</p>`;
};

/* Break text into lines of at most `width` characters, on spaces; a longer word is cut
   into pieces (as Python's textwrap does for ui/prt_editor.py's node captions). */
MK.wrapText = (text, width = 28) => {
  const lines = [];
  let line = "";
  String(text).replace(/\s+/g, " ").trim().split(" ").filter(Boolean).forEach((word) => {
    let w = word;
    while (w.length > width) { if (line) { lines.push(line); line = ""; } lines.push(w.slice(0, width)); w = w.slice(width); }
    if (!w) return;
    if (!line) line = w;
    else if (line.length + 1 + w.length <= width) line += " " + w;
    else { lines.push(line); line = w; }
  });
  if (line) lines.push(line);
  return lines;
};

/* ---------- The PRT tree (SVG) and its text summary ----------
   Nodes numbered from 1 as Moodle does, down a column in number order (the node table's order),
   each with a caption to its right: the node's description, or its answer test when it has none
   (as ui/prt_editor.py draws it). Every branch says the score change it makes ("= 1", "+ 0.3"),
   except a "+ 0" or "- 0" on a branch that goes on, which changes nothing; an "=" always shows,
   since it resets the score (STACK applies the change on every branch it passes).
   - A branch to the very next node is the straight line down (the spine), its change beside it.
   - A branch to any other node runs in a lane left of the column, into that node's circle with an
     arrow, so the order the nodes run in can be followed; its words sit under the caption.
   - A branch that stops ends in a box with its score.
   A node no branch leads to (other than node 1) is hatched until a Next points to it.
   True edges solid green with "T", false edges dashed red with "F": never colour alone.
   o.input: the answer box name for a node with no SAns. */
C.prtTree = (nodes, openIndex, o = {}) => {
  const R = 14;
  const goes = (x) => x !== null && x !== undefined && x >= 0 && x < nodes.length;
  const caption = (n) => {
    const desc = (n.description || "").trim();
    return desc ? { desc, text: desc } : { desc: "", text: `${n.test}(${n.sans || o.input || "ans1"}, ${n.tans})` };
  };
  // The change a branch makes: "= 1", "+ 0.3", "=AT"; "" for a "+ 0" or "- 0" that goes on.
  const change = (n, T, onward) => {
    const mode = (T ? n.truescoremode : n.falsescoremode) || "=";
    const score = String(T ? n.truescore ?? "1" : n.falsescore ?? "0");
    if (mode === "=AT") return "=AT";
    if (onward && (mode === "+" || mode === "-") && +score === 0) return "";
    return `${mode} ${score}`;
  };
  const branchWords = (n, T) => {
    const next = T ? n.truenext : n.falsenext;
    const c = change(n, T, goes(next));
    if (goes(next)) return `${c ? `score ${c}, then ` : ""}go to node ${next + 1}`;
    return `score ${c}, stop`;
  };
  // Each node's spine (the branch to the very next node), and every other branch that goes on (a jump).
  const spineOf = nodes.map((n, i) => (i + 1 >= nodes.length ? "" : n.falsenext === i + 1 ? "F" : n.truenext === i + 1 ? "T" : ""));
  const jumps = [];
  nodes.forEach((n, i) => [["T", n.truenext], ["F", n.falsenext]].forEach(([b, next]) => {
    if (goes(next) && b !== spineOf[i]) jumps.push({ from: i, to: next, b });
  }));
  // The shorter jumps run in the lanes nearest the column, so lines cross as little as possible.
  [...jumps].sort((a, b) => Math.abs(a.to - a.from) - Math.abs(b.to - b.from)).forEach((j, k) => { j.lane = k; });
  const LANE = 10;
  const X = 22 + (jumps.length ? jumps.length * LANE + 8 : 0); // the column of circles, right of the lanes
  const W = X + 250;
  const unreached = C.prtUnreached(nodes).map((k) => k - 1);
  const hatch = unreached.length ? MK.uid("hatch") : "";
  let top = 4, rows = "", edges = "";
  const cys = [];
  nodes.forEach((n, i) => {
    const cy = top + 16;
    cys.push(cy);
    const cap = caption(n);
    const lines = MK.wrapText(cap.text, 28);
    const lastBase = cy + 5 + (lines.length - 1) * 16;
    const capHtml = lines.map((l, k) => `<text class="cap${cap.desc ? "" : " cap--test"}" x="${X + 26}" y="${cy + 5 + k * 16}">${esc(l)}</text>`).join("");
    const lost = unreached.includes(i);
    rows += `<g class="${cx("n", i + 1 === openIndex && "is-open", lost && "is-unreached")}" data-act="open-node" data-arg="${i + 1}"><circle cx="${X}" cy="${cy}" r="${R}"${lost ? ` style="fill:url(#${hatch})"` : ""}/><text class="num" x="${X}" y="${cy + 5}" text-anchor="middle">${i + 1}</text>${capHtml}</g>`;
    // Branch rows under the caption (a little lower under a two-line caption, so the letter clears it).
    let ys = Math.max(cy + R, lastBase + 4) + 18;
    let lastBranch = cy + R - 4;
    [["T", n.truenext], ["F", n.falsenext]].forEach(([b, next]) => {
      if (b === spineOf[i]) return;
      const T = b === "T";
      const cls = T ? "e-true" : "e-false";
      const stub = `<path class="${cls}" d="M${X + 10} ${cy + 10} Q${X + 12} ${ys} ${X + 26} ${ys} H${X + 62}"/><text class="lbl lbl-${b.toLowerCase()}" x="${X + 36}" y="${ys - 5}">${b}</text>`;
      if (goes(next)) {
        // A jump: its change and where it goes here; its line runs in a lane to the left (drawn below).
        const c = change(n, T, true);
        const words = `${c ? `${c} ` : ""}→ node ${next + 1}`;
        const w = 16 + words.length * 7;
        edges += `${stub}<g class="jump"><rect x="${X + 64}" y="${ys - 11}" width="${w}" height="22" rx="4"/><text class="score" x="${X + 64 + w / 2}" y="${ys + 4}" text-anchor="middle">${esc(words)}</text></g>`;
      } else {
        edges += `${stub}<g class="stop"><rect x="${X + 64}" y="${ys - 11}" width="56" height="22" rx="4"/><text class="score" x="${X + 92}" y="${ys + 4}" text-anchor="middle">${esc(change(n, T, false))}</text></g>`;
      }
      lastBranch = ys;
      ys += 24;
    });
    top = lastBranch + 11 + 12;
  });
  // Spines, once every row's place is known: straight down from one circle to the next, the change beside it.
  nodes.forEach((n, i) => {
    const b = spineOf[i];
    if (!b) return;
    const c = change(n, b === "T", true);
    edges += `<path class="${b === "T" ? "e-true" : "e-false"}" d="M${X} ${cys[i] + R} V${cys[i + 1] - R}"/><text class="lbl lbl-${b.toLowerCase()}" x="${X + 6}" y="${cys[i + 1] - R - 8}">${b}${c ? ` ${esc(c)}` : ""}</text>`;
  });
  // Jumps: from the circle's left, out to the jump's lane, along it, and into the target's circle with an arrow.
  jumps.forEach((j) => {
    const laneX = X - R - 6 - j.lane * LANE;
    const fromY = cys[j.from], toY = cys[j.to];
    const turn = toY > fromY ? 8 : -8;
    edges += `<path class="${j.b === "T" ? "e-true" : "e-false"}" d="M${X - R} ${fromY} H${laneX + 8} Q${laneX} ${fromY} ${laneX} ${fromY + turn} V${toY - turn} Q${laneX} ${toY} ${laneX + 8} ${toY} H${X - R - 7}"/><path class="${j.b === "T" ? "a-true" : "a-false"}" d="M${X - R - 7} ${toY - 4} L${X - R} ${toY} L${X - R - 7} ${toY + 4} Z"/>`;
  });
  const H = top - 12 + 6;
  const summary = nodes.map((n, i) => {
    const cap = caption(n);
    const what = cap.desc ? `Node ${i + 1}, “${cap.desc}”` : `Node ${i + 1}, no description, tests ${cap.text}`;
    return `${what}: if true, ${branchWords(n, true)}; if false, ${branchWords(n, false)}.${unreached.includes(i) ? ` Nothing leads to node ${i + 1}.` : ""}`;
  }).join(" ");
  const defs = hatch ? `<defs><pattern id="${hatch}" patternUnits="userSpaceOnUse" width="6" height="6" patternTransform="rotate(45)"><rect class="hatch-bg" width="6" height="6"/><line class="hatch-line" x1="0" y1="0" x2="0" y2="6"/></pattern></defs>` : "";
  return `<svg class="prt-tree" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}" role="img" aria-label="The tree: ${nodes.length} ${nodes.length === 1 ? "node" : "nodes"}. ${esc(summary)}">${defs}${edges}${rows}</svg>`;
};
/* The nodes no branch leads to (other than node 1), numbered from 1: hatched in the drawing,
   and named in the warning under it. */
C.prtUnreached = (nodes) => {
  const goes = (x) => x !== null && x !== undefined && x >= 0 && x < nodes.length;
  const reached = new Set();
  nodes.forEach((n) => [n.truenext, n.falsenext].forEach((x) => { if (goes(x)) reached.add(x); }));
  return nodes.map((_, i) => i).filter((i) => i > 0 && !reached.has(i)).map((i) => i + 1);
};

/* ---------- Code fields: colours for [[...]], {@...@}, \( \) and HTML ---------- */
C.code = (text, o = {}) => {
  let s = esc(text);
  s = s.replace(/(\/\*[\s\S]*?\*\/)/g, '<span class="t-com">$1</span>');
  s = s.replace(/(\[\[[^\]]*\]\])/g, '<span class="t-block">$1</span>');
  s = s.replace(/(\{@[\s\S]*?@\}|\{#[\s\S]*?#\})/g, '<span class="t-cas">$1</span>');
  s = s.replace(/(\\\(|\\\)|\\\[|\\\])/g, '<span class="t-tex">$1</span>');
  s = s.replace(/(&lt;\/?[a-z][a-z0-9]*(?:\s[^&]*?)?&gt;)/gi, '<span class="t-html">$1</span>');
  if (o.errorLine) s = s.split("\n").map((line, i) => (i + 1 === o.errorLine ? `<span class="t-err">${line}</span>` : line)).join("\n");
  return `<div class="${cx("code", "no-mathjax", o.readOnly && "code--readonly")}" ${o.readOnly ? "" : 'contenteditable="true"'} role="textbox" aria-multiline="true" aria-label="${esc(o.label || "Code")}" ${o.readOnly ? 'aria-readonly="true"' : ""} spellcheck="false" data-code="${esc(o.key || "")}">${s}</div>`;
};
/* Show one language of a [[lang]] text (the it|en switch on code fields and previews). */
C.oneLang = (text, lang) => text.replace(/\[\[lang code='([^']+)'\]\]([\s\S]*?)\[\[\/lang\]\]/g, (_, codes, inner) => codes.split(",").map((c) => c.trim()).includes(lang) ? inner : "");

/* ---------- Toast ---------- */
/* Plain (the default), done (a tick: something saved, sent or added) or error (an alert sign; it
   stays until dismissed). A failure is also shown where it happened, never only here. */
C.toast = (t) => `<div class="${cx("toast", t.tone === "error" && "toast--error")}">${t.tone === "error" ? icon("alert") : t.done ? icon("check") : ""}<span class="grow">${esc(t.text)}</span>${t.action ? C.btn(t.action, { kind: "quiet", size: "sm", act: t.act, arg: t.arg }) : ""}<button type="button" class="chip__x" aria-label="Dismiss" data-act="toast-close">${icon("x")}</button></div>`;
})();
