/* conversations.js: My conversations (decision 9; plan 5 "A conversation's life" and 5.1
   foundation 3). A conversation is a job on our server, not tied to a tab: closing a tab
   doesn't stop it, a tab holds one at a time and can reattach to it. This file draws the
   page, the pill's summary (when this tab holds none and others are live), Alt+J's longer
   reach, and what a question's chat shows for an ended, crashed or moved conversation
   (question.js and questions.js call MK.convPanel and MK.convOpenHere).
   The hooks in ai.js (MK.onState, stop-run, go-run ...) are wrapped here, never replaced. */
"use strict";
(() => {
const { esc, icon, C, M } = MK;
const S = () => M.story;

/* A row's title: the question's own, or the bank's name for the Concierge. */
MK.convTitle = (r) => r.q ? (MK.q(r.q) || {}).title || r.q : MK.data.banks[r.bank].name;
/* Change a row here (Stop, End, opened): kept until the mockup bar resets the page. */
const setRow = (id, change) => { M.conv.rows[id] = { ...(M.conv.rows[id] || {}), ...change }; };

/* The story's conversation (c-quad) follows the live AI-author story. */
function storyRow(base, st) {
  const s = S();
  const ended = (outcome) => ({ ...base, state: "ended", outcome, when: "now", at: 0 });
  if (st === "done") return { ...base, ...base.alt.done };
  if (s.addedToBank) return ended("Added to bank as version 1");
  if (s.ended) return ended(s.outcome || "Kept as a draft");
  // Not started in this browser: shown as working, as the spec's static row; Stop and End change it here.
  if (!s.started) return { ...base, label: "Writing · attempt 2 of 3 · 1:12", ...(M.conv.rows[base.id] || {}) };
  // Where the story stands: on its own pages the pill's phase; away, where it was when you left.
  let phase = MK.storyPhase();
  const where = ["plan", "build", "review"].includes(M.route) ? M.route : s.lastRoute || "build";
  if (!phase) {
    if (where === "plan") phase = MK.state("plan") === "thinking" ? "thinking" : MK.state("plan") === "error" ? "error" : "waiting";
    else if (where === "build") { const b = MK.state("build"); phase = b === "stopped" || b === "down" ? "error" : b === "failed" ? "review" : /^s\d$/.test(b) ? "building" : "waiting"; }
    else phase = "review";
  }
  if (phase === "error") {
    const b = MK.state("build");
    if (where === "build" && b === "stopped") return ended("Stopped by you");
    if (where === "build" && b === "down") return { ...base, state: "error", label: "Stopped: STACK isn't answering", reason: "The draft is saved." };
    return { ...base, state: "error", label: MK.storyPillLabel("error") };
  }
  const step = phase === "building" && MK.buildSteps()[s.buildStep];
  const state = { thinking: "working", building: "working", stopping: "stopping", waiting: "wait", review: "wait" }[phase];
  return { ...base, state, label: MK.storyPillLabel(phase) + (step && step.time ? ` · ${step.time}` : "") };
}
/* Every other row: the data, the mockup bar's state, then what you changed here. */
const staticRow = (base, st) => ({ ...base, ...((base.alt || {})[st] || {}), ...(M.conv.rows[base.id] || {}) });
/* Words, group and tab for a row (the closed list of state words, spec section 4). */
function finish(r) {
  const group = r.state === "ended" ? "ended" : r.state === "working" || r.state === "stopping" ? "running" : "needs";
  const label = {
    working: r.label || "Working",
    stopping: "Stopping after this step…",
    wait: r.label || "Waiting for you",
    crashed: "Stopped: something went wrong",
    error: r.label,
    ended: `Ended · ${r.outcome || "Nothing changed"}`,
  }[r.state];
  // A tab holds one conversation at a time: this tab's is M.tabConv. Ended ones show no tab.
  const tab = group === "ended" ? null : r.id === M.tabConv ? "this" : r.tab === "this" ? null : r.tab;
  return { ...r, group, label, tab };
}
/* The rows, newest first. "empty" (a first visit) has none. */
MK.convRows = (st = MK.state("conversations")) => st === "empty" ? [] :
  MK.data.conversations.map((b) => finish(b.id === "c-quad" ? storyRow(b, st) : staticRow(b, st))).sort((a, b) => a.at - b.at);
MK.convRow = (id) => MK.convRows().find((r) => r.id === id) || null;
MK.convNeedsYou = () => MK.convRows().filter((r) => r.group === "needs").length;
const isLive = (r) => r && (r.state === "working" || r.state === "stopping" || r.state === "wait");
/* The conversation opened from the list, while you're still on the page it opened. */
MK.convOpenHere = () => M.convOpen && location.hash === M.convOpenAt ? MK.convRow(M.convOpen) : null;

/* ---------- The pill ---------- */
/* This tab's conversation when it isn't the story's (that one keeps today's pill). null: none. */
MK.tabConvPill = () => {
  if (!M.tabConv || M.tabConv === "c-quad") return null;
  const r = MK.convRow(M.tabConv);
  if (!r || r.group === "ended") return null;
  const state = { working: "working", stopping: "stopping", wait: "waiting", error: "error", crashed: "error" }[r.state];
  return C.runPill({ state, label: r.state === "wait" ? `${r.label} · ${MK.convTitle(r)}` : r.label });
};
/* The story's conversation before it starts in this browser: My conversations lists it as
   working in this tab (its static row), so once that page has been seen the pill shows it too,
   with its time and Stop (plan 3.1), instead of the summary. null: not shown. */
MK.storyStaticPill = () => {
  if (M.tabConv !== "c-quad" || S().started || !M.conv.othersLive) return null;
  const r = MK.convRow("c-quad");
  if (!r || (r.state !== "working" && r.state !== "stopping")) return null;
  const time = (/ · (\d+:\d\d)$/.exec(r.label) || [])[1] || "";
  return C.runPill({ state: r.state, label: r.label.replace(/ · \d+:\d\d$/, ""), time: r.state === "working" ? time : "", act: "conv-open", arg: "c-quad" });
};
/* This tab holds none, others are live: a summary with no Stop (Stop would be ambiguous).
   Its words keep a run that stopped apart from one waiting for you. */
MK.convSummaryPill = () => {
  if (!M.conv.othersLive) return "";
  const rows = MK.convRows().filter((r) => r.group !== "ended" && r.tab !== "this");
  if (!rows.length) return "";
  const waiting = rows.filter((r) => r.state === "wait").length;
  const stopped = rows.filter((r) => r.state === "crashed" || r.state === "error").length;
  const label = waiting && stopped ? `${waiting} waiting for you · ${stopped} stopped`
    : waiting ? `${MK.plural(waiting, "conversation")} waiting for you`
      : stopped ? `${MK.plural(stopped, "conversation")} stopped` : `${MK.plural(rows.length, "conversation")} running`;
  return C.runPill({ state: stopped ? "error" : waiting ? "waiting" : "working", label, stop: false, act: "go", arg: "conversations" });
};

/* ---------- Reattach, stop, end ---------- */
/* Where the story's conversation opens, setting the state that page needs. */
function openStory(r) {
  const s = S();
  if (MK.state("conversations") === "done" || s.addedToBank) { M.st.review = "added"; MK.onState("review", "added"); return "review"; }
  if (r.group === "ended") { M.st.question = "pastconv"; return "q-quad"; }
  if (!s.started) { M.st.build = "s2"; MK.onState("build", "s2"); s.started = true; return "build"; }
  if (r.label === MK.storyPillLabel("review")) return "review";
  return ["plan", "build", "review"].includes(M.route) ? M.route : s.lastRoute || "build";
}
MK.ACTIONS["conv-open"] = (id, el, e) => {
  if (e && el && el.tagName === "A") e.preventDefault(); // the action decides where it goes
  const r = MK.convRow(id);
  if (!r) return;
  const old = M.tabConv;
  const oldRow = old && old !== id ? MK.convRow(old) : null;
  const fromOther = r.tab === "other";
  // This tab now holds it; one held in another tab moves here (recommended, not decided).
  M.tabConv = id;
  if (id !== "c-quad" || !S().started) setRow(id, { tab: null });
  M.toast = null;
  if (isLive(oldRow)) MK.toast(`${MK.convTitle(oldRow)} keeps running. It's in My conversations.`, { action: "Back to it", act: "conv-open", arg: old });
  else if (fromOther) MK.toast("Opened here. The other tab now says where it went.");
  M.convOpen = id;
  M.chatOpen = true;
  // You asked to see it: on a tablet its bottom sheet opens (app.js keeps it open across the page change).
  M.sheetOpen = true; M.sheetOpenNext = true;
  let to;
  if (id === "c-quad") to = openStory(r);
  else if (r.who === "concierge") { M.bankId = r.bank; M.st.questions = "tidy"; M.tidyAsk = r.first; M.tidyReady = true; to = "questions"; }
  else if (r.state === "crashed") { M.st.question = "crashed"; setRow(id, { state: "ended", outcome: "Nothing changed" }); to = `q-${r.q}`; }
  else { M.st.question = r.group === "ended" ? "pastconv" : "normal"; to = `q-${r.q}`; }
  M.convOpenAt = `#${to}`;
  MK.go(to);
};
/* Stop (working) or End (waiting): no dialog. Focus goes to that row's Open button. */
MK.ACTIONS["conv-stop"] = (id) => {
  const r = MK.convRow(id);
  if (!isLive(r) || r.state === "stopping") { MK.toast("Nothing is running."); return; }
  const other = r.tab === "other" ? " The other tab shows it too." : "";
  const s = S();
  if (r.state === "working") {
    const done = () => { MK.toast(`Stopped. Nothing more runs or is billed.${other}`, { done: true }); MK.announce("Stopped. Nothing more runs or is billed."); MK.render(); };
    if (id === "c-quad" && s.started) {
      // The story's own Stop: on the build page as before; elsewhere it finishes this step first.
      if (M.route === "build") { MK.ACTIONS["stop-run"](); return; }
      s.buildPlaying = false; s.stopping = true;
      setTimeout(() => { s.stopping = false; s.ended = true; s.outcome = "Stopped by you"; s.lastPhase = null; done(); }, 1600);
    } else {
      setRow(id, { state: "stopping" });
      setTimeout(() => { setRow(id, { state: "ended", outcome: "Stopped by you", when: "now", at: 0 }); done(); }, 1600);
    }
  } else if (r.who === "concierge") {
    setRow(id, { state: "ended", outcome: "Nothing changed", when: "now", at: 0 });
    MK.toast(`Conversation ended. Nothing was changed.${other}`, { done: true });
  } else {
    if (id === "c-quad" && s.started) { s.ended = true; s.outcome = "Kept as a draft"; s.lastPhase = null; s.buildPlaying = false; }
    else setRow(id, { state: "ended", outcome: "Kept as a draft", when: "now", at: 0 });
    MK.toast(`Conversation ended. Your draft stays; you can come back to it.${other}`, { done: true });
  }
  setTimeout(() => document.querySelector(`[data-focus-key="conv-open-${id}"]`)?.focus(), 0);
};
/* A new, blank conversation in this panel (Michele's rule: no greeting). */
MK.ACTIONS["conv-new"] = () => {
  M.convOpen = null; M.convOpenAt = null;
  if (M.route === "questions") { M.st.questions = "normal"; M.tidyAsk = null; M.tidyReady = null; }
  else M.st.question = "normal";
  setTimeout(() => document.getElementById(M.route === "questions" ? "composer-concierge" : "composer-q")?.focus(), 30);
};
MK.ACTIONS["conv-resume"] = () => { M.st.question = "normal"; MK.toast("Picked up: a new conversation on this question, with everything said so far. (Mockup: nothing runs.)"); };
MK.ACTIONS["conv-take-back"] = () => { M.st.question = "normal"; MK.toast("Opened here. The other tab now says where it went."); };

/* ---------- ai.js's hooks, wrapped ---------- */
const prevStop = MK.ACTIONS["stop-run"];
const prevGo = MK.ACTIONS["go-run"];
const prevOnState = MK.onState;
/* Ctrl+. and the pill's Stop/End: still only this tab's conversation. */
MK.ACTIONS["stop-run"] = (...a) => {
  // A run on this page (a quick change, a Concierge turn) stops as its own Stop stops it.
  const run = MK.pageRun && MK.pageRun();
  if (run) return MK.ACTIONS[run.stop]();
  if (M.tabConv && M.tabConv !== "c-quad") {
    if (isLive(MK.convRow(M.tabConv))) return MK.ACTIONS["conv-stop"](M.tabConv);
    MK.toast("Nothing is running."); return undefined;
  }
  const s = S();
  // The story's static row, shown in the pill: Stop stops it as the list's Stop does.
  if (MK.storyStaticPill() && MK.convRow("c-quad").state === "working") return MK.ACTIONS["conv-stop"]("c-quad");
  const phase = MK.storyPhase();
  // A build playing while you're on another page stops after its step, as from the list.
  if (phase === "building" && M.route !== "build") return MK.ACTIONS["conv-stop"]("c-quad");
  const was = s.ended;
  const out = prevStop(...a);
  if (!was && s.ended) { s.outcome = phase === "waiting" || phase === "review" ? "Kept as a draft" : "Stopped by you"; s.buildPlaying = false; }
  return out;
};
/* Alt+J, "Jump to what needs you": this tab's conversation as before; otherwise the one row
   in Needs you, else My conversations while anything is live, else says so. */
MK.ACTIONS["go-run"] = (...a) => {
  // A run on this page is already in view: Alt+J (and the pill's words) go to its Stop.
  if (MK.pageRun && MK.pageRun()) { M.focusNext = '[data-focus-key="card-stop"], [data-focus-key="composer-stop"]'; return undefined; }
  if (M.tabConv && M.tabConv !== "c-quad" && isLive(MK.convRow(M.tabConv))) return MK.ACTIONS["conv-open"](M.tabConv);
  if ((M.tabConv === "c-quad" || !M.tabConv) && MK.storyPhase()) return prevGo(...a);
  const rows = MK.convRows();
  const needs = rows.filter((r) => r.group === "needs");
  if (needs.length === 1) return MK.ACTIONS["conv-open"](needs[0].id);
  if (rows.some((r) => r.group !== "ended")) { MK.go("conversations"); return undefined; }
  MK.toast("Nothing needs you right now.");
  return undefined;
};
MK.onState = (screen, st) => {
  prevOnState(screen, st);
  // The page's states reset its rows; the summary pill shows only after a visit in a state with live rows.
  if (screen === "conversations") { M.conv.rows = {}; M.conv.othersLive = st === "normal" || st === "error"; }
  if (["plan", "build", "review"].includes(screen) && !S().ended) S().outcome = null;
};
/* How the story's conversation ended, for its row. */
[["keep-draft", "Kept as a draft"], ["do-discard", "Discarded"]].forEach(([act, outcome]) => {
  const prev = MK.ACTIONS[act];
  MK.ACTIONS[act] = (...a) => { const out = prev(...a); S().outcome = outcome; return out; };
});
const prevAdd = MK.ACTIONS["do-add-ai"];
MK.ACTIONS["do-add-ai"] = (...a) => { S().outcome = "Added to bank as version 1"; return prevAdd(...a); };
// Starting the story again starts a new conversation (Discard or End had ended the last one).
const prevStart = MK.ACTIONS["start-planning"];
MK.ACTIONS["start-planning"] = (...a) => { S().ended = false; S().outcome = null; return prevStart(...a); };

/* Before each page renders (this listener is added before app.js's): the story's pages hold its
   conversation in this tab; leaving the page a conversation was opened on closes it, so coming
   back normally shows a blank chat; arriving at My conversations shows the pill's summary. */
window.addEventListener("hashchange", () => {
  const h = location.hash;
  const route = h.replace(/^#/, "");
  if (["plan", "build", "review"].includes(route)) { M.tabConv = "c-quad"; S().lastRoute = route; }
  if (M.convOpenAt && h !== M.convOpenAt) {
    if (M.convOpen === "c-tidy" && M.st.questions === "tidy") M.st.questions = "normal";
    if (["pastconv", "crashed", "moved"].includes(M.st.question)) M.st.question = "normal";
    M.convOpen = null; M.convOpenAt = null;
  }
  if (route === "conversations") M.conv.othersLive = ["normal", "error", "loading", "cantload"].includes(MK.state("conversations"));
});

/* ---------- A question's chat, for a conversation opened from the list (question.js) ----------
   pastconv: an ended one, read-only. crashed: the server restarted mid-run. moved: another tab holds it.
   Returns { body, foot } or null. */
MK.convPanel = (q, st) => {
  if (!["pastconv", "crashed", "moved"].includes(st)) return null;
  const open = M.convOpen ? MK.convRow(M.convOpen) : null;
  const r = open && open.q === q.id ? open : MK.convRows("normal").find((x) => x.q === q.id) || null;
  if (st === "moved") {
    const held = M.tabConv && (MK.convRow(M.tabConv) || {}).q === q.id;
    return { foot: "", peek: { icon: "external", text: "Open in another tab" }, body: `<div class="card card--sunken stack-s" role="status"><p><b>${held ? "This conversation is now open in another tab." : "Your conversation on this question is open in another tab."}</b></p><p class="small muted">It carries on there. A conversation is open in one tab at a time.</p><div>${C.btn("Open it here", { size: "sm", act: "conv-take-back" })}</div></div>` };
  }
  if (st === "crashed") {
    return { foot: "", peek: { icon: "alert", text: "Stopped: our server restarted" }, body: `${r ? C.msgYou(`<p>${esc(r.first)}</p>`) : ""}${C.errorCard("Our server restarted while the assistant was working.", "Nothing had been saved yet, so the question is as it was.", C.btn("Pick up where it stopped", { kind: "primary", size: "sm", act: "conv-resume" }) + C.btn("New conversation", { size: "sm", act: "conv-new" }))}` };
  }
  const when = r && r.when ? r.when.charAt(0).toUpperCase() + r.when.slice(1) : "";
  const outcome = r && r.group === "ended" ? r.outcome : "Nothing changed";
  return {
    peek: { icon: "check", text: `Ended · ${outcome}` },
    body: `${r ? C.msgYou(`<p>${esc(r.first)}</p>`, { context: `${when} · with the Planner` }) : ""}${C.handoff("Earlier messages are kept with the conversation")}${C.statusLine(`Ended · ${esc(outcome)}`, "check")}
      ${C.note("The mockup doesn't replay old transcripts; the real page shows the whole conversation, read-only.")}`,
    foot: C.composer({ locked: `<p>This conversation has ended.</p><div>${C.btn("New conversation", { size: "sm", act: "conv-new" })}</div>` }),
  };
};
/* The locked composer of an ended Concierge conversation opened from the list (questions.js). */
MK.convEndedFoot = (who) => {
  const r = MK.convOpenHere();
  return r && r.who === who && r.group === "ended" ? C.composer({ locked: `<p>This conversation has ended.</p><div>${C.btn("New conversation", { size: "sm", act: "conv-new" })}</div>` }) : undefined;
};

/* ---------- The page ---------- */
const GROUPS = [["needs", "Needs you", "Conversations that need you"], ["running", "Running", "Conversations running"], ["ended", "Ended in the last 30 days", "Conversations ended in the last 30 days"]];
const KIND = { working: "live", stopping: "stopping", wait: "wait", error: "error", crashed: "error", ended: "ended" };
/* Where the row's link points (the action itself decides, and sets the state the page needs). */
const hrefFor = (r) => r.id === "c-quad" ? (r.group === "ended" ? "#q-quad" : "#build") : r.who === "concierge" ? "#questions" : `#q-${r.q}`;
function rowHtml(r) {
  const title = MK.convTitle(r);
  const meta = r.who === "concierge" ? "Concierge · the whole bank" : `Planner · ${MK.data.banks[r.bank].name}${r.request ? ` · from request #${r.request}` : ""}`;
  const where = [r.tab === "this" ? "Open in this tab" : r.tab === "other" ? "Open in another tab" : "", r.when].filter(Boolean).join(" · ");
  const who = r.who === "concierge" ? "the Concierge" : "the Planner";
  const openWord = r.tab === "other" && isLive(r) ? "Open here" : "Open";
  const btns = [C.btn(openWord, { size: "sm", act: "conv-open", arg: r.id, label: `${openWord}: ${title}`, focusKey: `conv-open-${r.id}`, title: openWord === "Open here" ? "It moves to this tab; the other tab says so." : "" })];
  if (r.state === "working") btns.push(C.btn("Stop", { kind: "stop", size: "sm", icon: "stop", act: "conv-stop", arg: r.id, label: `Stop ${who} on ${title}`, title: "Stop the assistant", focusKey: `conv-stop-${r.id}` }));
  if (r.state === "wait") btns.push(C.btn("End", { kind: "stop", size: "sm", icon: "stop", act: "conv-stop", arg: r.id, label: `End ${who} conversation on ${title}`, title: r.who === "concierge" ? "End this conversation. Nothing was changed." : "End this conversation. Your draft stays.", focusKey: `conv-stop-${r.id}` }));
  return `<tr><td class="wrap"><a href="${hrefFor(r)}" data-act="conv-open" data-arg="${r.id}"><b>${esc(title)}</b></a><span class="muted small conv-meta">${esc(meta)}</span><span class="muted small conv-first">“${esc(r.first)}”</span></td>
    <td class="conv-where">${C.convState({ kind: KIND[r.state], label: r.label, reason: r.state === "crashed" || r.state === "error" ? r.reason : "" })}${where ? `<span class="muted small">${esc(where)}</span>` : ""}</td>
    <td><div class="btn-group">${btns.join("")}</div></td></tr>`;
}
const table = (caption, rows) => `<div class="table-wrap"><table class="dtable conv-table"><caption class="sr-only">${esc(caption)}</caption>
  <colgroup><col><col class="conv-col-where"><col class="conv-col-act"></colgroup><thead><tr><th scope="col">Conversation</th><th scope="col">Where it is</th><th scope="col"><span class="sr-only">Actions</span></th></tr></thead><tbody>${rows.map(rowHtml).join("")}</tbody></table></div>`;

MK.SCREENS.conversations = {
  title: "My conversations",
  states: [["normal", "One running"], ["error", "A run failed"], ["done", "All ended"], ["empty", "First visit"], ["loading", "Loading"], ["cantload", "Can't load"]],
  render() {
    const st = MK.state("conversations");
    let body;
    if (st === "empty") {
      body = C.empty("No conversations yet.", "A conversation starts when you write to an assistant: the Concierge beside your questions, or the Planner beside a question. It keeps going when you close the tab, and you find it here.", C.btn("Go to your questions", { href: "#questions" }), { icon: "chat" });
    } else if (st === "loading") {
      body = `<p class="row-s muted" role="status"><span class="spinner" aria-hidden="true"></span>Loading your conversations…</p>${C.skeletonRows(4)}`;
    } else if (st === "cantload") {
      body = C.errorCard("We couldn't load your conversations.", "Nothing is lost: they're kept on our side, and the ones running carry on.", C.btn("Try again", { act: "mk-state", arg: "normal" }), "The server didn't answer within 10 seconds.");
    } else {
      const rows = MK.convRows(st);
      const quiet = !rows.some((r) => r.group !== "ended") ? '<p class="muted">Nothing is running.</p>' : "";
      body = GROUPS.map(([g, heading, caption]) => {
        const list = rows.filter((r) => r.group === g);
        if (!list.length) return "";
        return `<section class="stack-s" aria-labelledby="conv-${g}">${g === "ended" ? quiet : ""}<h2 class="t-h3" id="conv-${g}">${esc(heading)} <span class="muted">(${list.length})</span></h2>${table(caption, list)}
          ${g === "ended" ? `<div>${C.btn("Show older", { kind: "quiet", size: "sm", act: "toast", arg: "The mockup lists only the last 30 days." })}</div>` : ""}</section>`;
      }).join("") + `<p class="muted small">What the assistants used is in ${C.link("Usage", "#usage")}.</p>`;
    }
    return `<div class="page page--narrow">${C.back("#questions", "Questions")}
      <div class="page-head"><div class="page-head__title"><h1 class="t-h1">My conversations</h1><p class="muted small">They keep running on our side when you close a tab. Open one to carry on.</p></div></div>
      ${/* Recommended rules the plan hasn't settled: flagged, so they show with Notes off too. */
      C.draftFlag("guess", "“Open here” moves a conversation another tab holds into this tab (rather than two tabs watching one) · only your own conversations are listed · ended ones are kept 30 days · one waiting 4 hours with no reply ends by itself and keeps its draft.", { line: true })}
      ${body}
      ${C.note("Decision 9 and plan §5.1: a conversation is a job on our server, not tied to a tab; a tab holds one at a time and can reattach to it. Real: the question titles and the bank names. Illustrative: the first messages, times, outcomes and tabs. No amounts here: Usage has them.")}</div>`;
  },
};
})();
