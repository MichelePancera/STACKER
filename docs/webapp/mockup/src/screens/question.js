/* question.js: a question's page (preview + assistant), in two arrangements
   (guided: the question at the centre; conversation-first: the chat wide,
   the question beside it as cards), Versions & compare, and the download
   for Moodle. Opening or previewing anything sends, bills and creates nothing. */
"use strict";
(() => {
const { esc, icon, C, M } = MK;

/* The two arrangements share every piece; only the placement differs (plan 3.6). */
MK.questionLayout = (o) => {
  if (M.arrangement === "conversation") {
    // The chat fills the main column from the top; the question's name, road and cards sit beside it.
    return `<div class="page"><div class="qpage qpage--conv"><div class="conv-col">${o.convAssistant || o.assistant}</div><div class="qcards">${o.head}${o.cards}</div></div></div>`;
  }
  if (!o.assistant) return `<div class="page"><div class="qpage qpage--single"><div class="qmain">${o.head}${o.main}</div></div></div>`;
  return `<div class="page"><div class="qpage"><div class="qmain">${o.head}${o.main}</div>${o.assistant}</div></div>`;
};
/* Open requests (the bank's issues) about a question. In the real app: issues whose
   linked draft changes this question's file, or that name its idnumber or title. */
MK.requestsAbout = (qid) => MK.data.requests.filter((r) => (r.about || []).includes(qid));
MK.ACTIONS["pick-request"] = (n) => { const p = (M.form.reqPicked = M.form.reqPicked || {}); p[n] = !p[n]; };
MK.ACTIONS["drop-file"] = () => { M.attached = null; };
MK.ACTIONS["drop-chat-file"] = (i) => { M.chatFiles.splice(+i, 1); };
/* The paperclip: open the picker without re-rendering, so the input that gets the files stays in the page. */
MK.ACTIONS["pick-files"] = (key) => { document.getElementById(`file-${key}`)?.click(); return false; };
MK.addFiles = (fileList) => {
  const files = [...fileList].slice(0, 6);
  if (!files.length) return;
  let pending = files.length;
  const done = () => { if (--pending === 0) MK.render(); };
  files.forEach((f) => {
    const name = f.name && f.name !== "image.png" ? f.name : `Screenshot ${M.chatFiles.length + 1}.png`;
    const item = { name, kind: f.type.startsWith("image/") ? "image" : "file", size: f.size, url: null };
    M.chatFiles.push(item);
    if (item.kind === "image" && f.size < 8e6) {
      const reader = new FileReader();
      reader.onload = () => { item.url = reader.result; done(); };
      reader.onerror = done;
      reader.readAsDataURL(f);
    } else done();
  });
};
document.addEventListener("change", (e) => { if (e.target.dataset && e.target.dataset.files && e.target.files) { MK.addFiles(e.target.files); e.target.value = ""; } });
document.addEventListener("paste", (e) => {
  const box = e.target.closest && e.target.closest(".composer, .describe-box");
  const files = e.clipboardData && e.clipboardData.files;
  if (box && files && files.length) { e.preventDefault(); MK.addFiles(files); }
});
document.addEventListener("dragover", (e) => { if (e.target.closest && e.target.closest(".composer, .describe-box")) e.preventDefault(); });
document.addEventListener("drop", (e) => {
  if (!(e.target.closest && e.target.closest(".composer, .describe-box"))) return;
  e.preventDefault();
  if (e.dataTransfer && e.dataTransfer.files.length) MK.addFiles(e.dataTransfer.files);
});
const qcard = (title, body, right = "") => `<section class="qcard" aria-label="${esc(title)}"><div class="qcard__head"><h2 class="eyebrow">${esc(title)}</h2>${right}</div><div class="qcard__body">${body}</div></section>`;
MK.qcard = qcard;

/* Where the question stands, read once by its road, its badge, its version button and its
   primary button, so the four always agree. The ways a page can hold something not yet in the bank:
   - quickDraft: a quick change saved as a draft; quickOpen: a quick change being made or waiting in the chat
   - handNew: the hand story's new question, written in the editor and not added yet
   - ownDraft: your own saved draft of a question already in the bank (a hand edit)
   - aiDraft: the AI story's question, its conversation ended without Add to bank
   added: one of those added from here (the version count goes up by one). */
function standing(q, st) {
  const quickKeptBank = st === "quickkept" && M.quickKept !== "draft";
  const quickDraft = st === "quickkept" && M.quickKept === "draft";
  const quickOpen = st === "quick" || st === "quickready";
  const handNew = q.id === "quad" && M.handNew && !M.handAdded.quad;
  const ownAdded = !!(q.draft && q.draft.by === "you" && M.handAdded[q.id]);
  const ownDraft = !!(q.draft && q.draft.by === "you" && !ownAdded);
  const aiDraft = q.story && !M.handNew && !M.story.addedToBank;
  const v = (q.v || 0) + (quickKeptBank || ownAdded ? 1 : 0);
  return { quickKeptBank, quickDraft, quickOpen, handNew, ownAdded, ownDraft, aiDraft, added: quickKeptBank || ownAdded, v };
}
/* What the next step is, given where the question is (one primary per view). */
function primaryFor(q, st) {
  const b = MK.data.banks[q.bank];
  const s = standing(q, st);
  // A quick change being made or ready: the next step is in its card in the chat (Keep it), not here.
  if (s.quickOpen) return "";
  // Not in the bank yet: adding it comes before any send (the road says so too).
  if (s.quickDraft || s.handNew || s.ownDraft) return C.btn("Add to bank", { kind: "primary", act: "add-from-page", arg: q.id });
  if (s.aiDraft) return C.btn("Add to bank", { kind: "primary", act: "dialog", arg: "add-to-bank-ai" });
  // A book that uses it: putting it in the book is the next step, until a pull request waits there.
  const ex = MK.bookExerciseOf(q);
  if (ex && !b.link) return M.bookOpened[ex.id] ? "" : C.btn("Put it in the book", { kind: "primary", icon: "book", act: "book-embed-open", arg: ex.id });
  // Nothing uses the bank yet: the road ends in it, and Download for Moodle waits in More (Moodle is optional, plan §4).
  if (!b.link) return "";
  if (s.added || q.moodle === "send" || q.moodle === "new") return C.btn("Send to Moodle", { kind: "primary", icon: "send", href: "#moodle-send" });
  if (q.moodle === "moodle" || q.moodle === "both") return C.btn("Bring from Moodle", { kind: "primary", icon: "bring", href: "#moodle-bring" });
  return "";
}
/* A road that isn't the AI author's ending In Moodle is a best guess (plan 3.7, and §4: Moodle is
   optional, 2026-10-06). One slim flag says why, in one line: how its start differs, then its end.
   Shown only where the road differs from that one, not on every page (the lighter option). */
const ROAD_START = {
  hand: "Made by hand: no Plan, Build or Review.",
  quick: "A quick change: no plan, no build.",
  bank: "How it was made isn't recorded, so it starts at In your bank.",
};
const ROAD_FINISH = {
  "": "Nothing uses this bank yet, so it ends at In your bank.",
  book: "It ends at the book that uses it, not Moodle.",
  both: "It ends at both places that use it.",
};
MK.roadFlag = (made, end) => {
  // The commonest pair in one short sentence, so the flag stays one line.
  const words = made === "bank" && end === "" ? "How it was made isn't recorded and nothing uses this bank yet, so the road is just In your bank."
    : [made !== "ai" ? ROAD_START[made] : "", end !== "moodle" ? ROAD_FINISH[end] : ""].filter(Boolean).join(" ");
  return words ? C.draftFlag("guess", `${words} Not decided (plan §3.7, §4).`, { line: true }) : "";
};
/* The road on the way the current draft or version was made (plan 3.3; a best guess, plan 3.7):
   a quick change, a hand edit (the hand story's question, or your own draft of a question in the
   bank), the AI story's question, or, for everything else, "bank": already in the bank, how it
   was made not recorded. In the product, how it was made comes from the draft's record (an AI
   conversation, hand saves, a quick change); our server could write it into the version's record
   once added. Returns { html, made }. */
function roadFor(q, st) {
  const end = MK.roadEnd(q);
  const linked = end === "moodle" || end === "both";
  const s = standing(q, st);
  if (QUICK_STATES.includes(st)) {
    return { made: "quick", end, html: C.road(s.quickKeptBank ? "bank" : "check", { made: "quick", end, lastSub: s.quickKeptBank && linked ? "to send" : "", lastAttention: s.quickKeptBank && linked }) };
  }
  // Your own draft follows what last changed it: a hand edit, saved; once added, it waits for the next send.
  if (s.ownDraft || s.ownAdded) {
    return { made: "hand", end, html: C.road(s.ownAdded ? "bank" : "check", { made: "hand", end, lastSub: s.ownAdded && linked ? "to send" : "", lastAttention: s.ownAdded && linked }) };
  }
  const made = q.id === "quad" && M.handNew ? "hand" : q.story ? "ai" : "bank";
  // The last step's few words: Moodle's state, or where the book stands (a pull request waiting, or not yet).
  const ex = MK.bookExerciseOf(q);
  const sub = linked ? { send: "to send", new: "not yet", moodle: "changed in Moodle", both: "changed in both", in: "30 Sep" }[q.moodle]
    : end === "book" ? (M.bookOpened[ex.id] ? "waiting for the book's owners" : "not yet") : "";
  const inMoodle = linked && q.moodle === "in";
  const atBank = inMoodle ? "end" : "bank";
  const current = made === "hand" ? (M.handAdded.quad ? atBank : M.handChecked ? "check" : "write") : made === "ai" && s.aiDraft ? "review" : atBank;
  const reachedBank = current === "bank" || current === "end";
  return { made, end, html: C.road(current, { made, end, lastSub: reachedBank ? sub : "", lastAttention: reachedBank && linked && !inMoodle }) };
}
/* Add to bank from the question's page: the same dialog as the editor's, for this question. */
MK.ACTIONS["add-from-page"] = (id) => { M.editorId = id; M.dialog = { id: "add-to-bank", arg: "page" }; M.openMenu = null; };

/* "Own answer marked down" (plan 3.3 Preview: a red warning when your own correct answer gets
   less than full marks). Illustrative: no reference question has this problem, so the state
   marks down the first answer box's tree to 0.5. The plain words name the box by what it holds;
   the technical names show only with the Settings switch on. */
const BOX_WORDS = { u0702: "to the equation box" };
function markedDown(q, sample) {
  const own = sample.grades[0];
  const prt = own && Object.keys(own.scores).find((k) => k !== "total");
  if (!prt) return null;
  const box = prt.startsWith("prt_") ? prt.slice(4) : "";
  return { prt, box, score: 0.5, boxWords: BOX_WORDS[q.id] || "in the first answer box" };
}
function markedDownWarning(q, sample) {
  const down = sample && markedDown(q, sample);
  if (!down) return "";
  const tech = M.techNames ? ` <span class="tech">${esc(down.box)} · ${esc(down.prt)}</span>` : "";
  return `<div class="err-card" role="alert"><p class="err-card__title">${icon("alert")}<span>Your own correct answer ${esc(down.boxWords)} gets ${down.score} of 1: students who answer correctly would lose marks.</span></p>${tech ? `<p class="small">${tech}</p>` : ""}<div class="btn-group">${C.btn("Ask the AI author to fix it", { size: "sm", act: "ask-ai", arg: "marks" })}${C.btn("Edit it myself", { size: "sm", href: `#edit-${q.id}` })}</div>${C.note("Illustrative 0.5: STACK gave every reference question's own answers full marks.", { always: true })}</div>`;
}

/* Teacher's view: variant, note, teacher's answers and the marks they get. */
function teacherView(q, sample, st) {
  const r = MK.renderOf(sample);
  const answers = Object.entries(r.inputs).map(([name, info]) => {
    const s = info.sample || {};
    const v = s[""] !== undefined ? s[""] : s._val !== undefined ? s._val : Object.keys(s).filter((k) => /^_\d+$/.test(k)).map((k) => info.options[s[k]] || s[k]).join(", ");
    return `<tr><th scope="row"><code>${esc(name)}</code></th><td><code>${esc(info.options && s[""] !== undefined && info.options[s[""]] ? `${s[""]}: ${info.options[s[""]]}` : v)}</code></td></tr>`;
  }).join("");
  const own = sample.grades[0];
  // In the "marked down" state the table shows the same illustrative 0.5 as the warning at the top;
  // STACK's real measured marks (sample.grades) are never changed.
  const down = st === "warn" ? markedDown(q, sample) : null;
  const marks = own ? Object.entries(own.scores).filter(([k]) => k !== "total").map(([prt, real]) => {
    const sc = down && down.prt === prt ? down.score : real;
    return `<tr><th scope="row"><code>${esc(prt)}</code></th><td>${sc >= 1 ? `<span class="ok">${icon("check")}</span> ${sc}` : `<span class="bad">${sc}</span>${down && down.prt === prt ? ` <span class="muted small">(illustrative)</span>` : ""}`}</td></tr>`;
  }).join("") : `<tr><td colspan="2" class="muted">Not measured for the mockup.</td></tr>`;
  // The warning itself sits at the top of the page (markedDownWarning); here, one quiet line points to it.
  const warn = down ? `<p class="small"><span class="bad">${icon("alert")}</span> Your own answer ${esc(down.boxWords)} gets ${down.score}, not full marks: see the warning at the top.</p>` : "";
  const moodleLine = MK.inMoodle(q) ? `<p class="small">In Moodle: bank version ${q.v} · Moodle version 7 · sent 30 Sep · ${C.link("Open in Moodle", "https://moodle.your-school.example", { external: true })}</p>` : "";
  return `${warn}<dl class="kv small"><dt>Variant number</dt><dd class="num">${sample.seed}</dd><dt>Question note</dt><dd>${r.note}</dd></dl>
    <table class="teacher-table"><caption class="sr-only">Teacher's answers</caption><thead><tr><th scope="col">Answer box</th><th scope="col">Teacher's answer</th></tr></thead><tbody>${answers}</tbody></table>
    <table class="teacher-table"><caption class="sr-only">Marks the teacher's answers get</caption><thead><tr><th scope="col">How it's marked</th><th scope="col">Teacher's answers get</th></tr></thead><tbody>${marks}</tbody></table>${moodleLine}`;
}

/* ---------- The quick change (Michele 2026-10-05: "add it") ----------
   A small, contained request skips the plan and the build loop: the AI author
   returns targeted edits, STACK checks them, and you keep them (Add to bank or
   Save draft, as for a hand edit) or undo them. Nothing is created until you keep it.
   One example, on the plane question: a wording change in the English text.
   The changed preview is STACK's render of version 3 with that one word swapped. */
const QUICK = {
  u0702: { ask: "In the English text, say “Find” instead of “Determine”.", where: "Question text (English)", from: "Determine a Cartesian equation", to: "Find a Cartesian equation", del: "Determine", add: "Find", match: /find|determine/i },
};
const QUICK_STATES = ["quick", "quickready", "quickkept"];
MK.quickFor = (qid) => QUICK[qid];
/* The changed version's sample: the same render with the edit applied to its English text. */
function quickSampleKey(key, qc) {
  const k = `${key}quick`;
  if (!MK.samples[k]) {
    const base = MK.samples[key];
    MK.samples[k] = { ...base, render: Object.fromEntries(Object.entries(base.render).map(([l, r]) => [l, l === "en" ? { ...r, html: r.html.replace(qc.from, qc.to) } : r])) };
  }
  return k;
}
function quickConversation(q, st, qc) {
  const step = (state, text) => `<li class="step step--${state}"><span class="step__icon" aria-hidden="true">${state === "done" ? "✓" : ""}</span><div>${text}</div><span class="step__aside"></span></li>`;
  const parts = [
    C.msgYou(`<p>${esc(M.quickAsk || qc.ask)}</p>`, { context: `Looking at: ${q.title} · version ${q.v}` }),
    C.msgAgent("planner", "<p>That's a small change, so no plan: the AI author makes it directly.</p>"),
  ];
  if (st === "quick") {
    parts.push(C.kindCard("Quick change", `<ol class="steps">${step("done", `AI author changed the ${qc.where.charAt(0).toLowerCase() + qc.where.slice(1)}`)}${step("current", "Checking with STACK…")}</ol>`, { live: true, right: `<span class="row-s"><span class="run-pill__time">0:14</span>${C.btn("Stop", { kind: "stop", size: "sm", icon: "stop", act: "quick-stop", focusKey: "card-stop" })}</span>`, aria: "Quick change, in progress" }));
  } else if (st === "quickready") {
    parts.push(C.kindCard("Quick change", `<div class="diff-line"><span><b>${esc(qc.where)}</b></span><span><span class="diff-del">${esc(qc.del)}</span> → <span class="diff-add">${esc(qc.add)}</span></span></div>
      <ul class="fact-list"><li><span class="ok">${icon("check")}</span>It builds in STACK</li><li><span class="ok">${icon("check")}</span>Question tests: the same marks as before</li></ul>
      <div class="btn-group">${C.btn("Keep it", { kind: "primary", act: "dialog", arg: "quick-keep" })}${C.btn("Undo", { act: "quick-undo" })}</div>`, { aria: "Quick change, ready" }));
  } else {
    const draft = M.quickKept === "draft";
    parts.push(`<div class="receipt" role="status"><p class="row-s"><span class="ok">${icon("check")}</span><b>${draft ? "Saved as a draft." : `Kept: version ${q.v + 1} is now the current one.`}</b></p><p class="small">${draft ? "Your bank keeps version 3 until you add the draft." : MK.data.banks[q.bank].link ? "Moodle gets it at your next send." : ""}</p></div>`);
  }
  return parts.join("");
}
MK.quickSend = (text) => {
  const qc = QUICK[M.questionId];
  if (!qc) return false;
  if (!qc.match.test(text)) { M.form["composer-q"] = qc.ask; MK.toast("The mockup knows one quick change on this question. It's in the box now: press Send."); return true; }
  M.quickAsk = text; M.form["composer-q"] = ""; M.chatFiles = []; M.quickKept = null;
  M.st.question = "quick";
  setTimeout(() => { if (MK.state("question") === "quick") { M.st.question = "quickready"; MK.announce("Quick change ready: keep it or undo it."); MK.render(); } }, 2600);
  return true;
};
MK.ACTIONS["quick-stop"] = () => { M.st.question = "normal"; MK.toast("Stopped. Nothing was changed.", { done: true }); };
MK.ACTIONS["quick-undo"] = () => { M.st.question = "normal"; M.quickAsk = null; MK.toast("Undone. Nothing was saved.", { done: true }); };
MK.DIALOGS["quick-keep"] = () => {
  const q = MK.q(M.questionId) || MK.q("u0702");
  const how = M.form.quickHow || "bank";
  return C.dialog("Keep this change?", `
    ${MK.write.problem(how === "draft" ? "save the draft" : "add it to your bank", "The change is kept here, and your bank wasn't changed.")}
    <fieldset class="stack-s" style="border:0;padding:0;margin:0"><legend class="sr-only">How to keep it</legend>
      <label class="check"><input type="radio" name="quick-how" ${how === "bank" ? "checked" : ""} data-act="quick-how" data-arg="bank"><span><b>Add to bank</b><br><span class="muted small">It becomes version ${q.v + 1}, the current one.</span></span></label>
      <label class="check"><input type="radio" name="quick-how" ${how === "draft" ? "checked" : ""} data-act="quick-how" data-arg="draft"><span><b>Save as a draft</b><br><span class="muted small">The bank keeps version ${q.v} for now.</span></span></label></fieldset>
    ${MK.write.failSwitch()}`,
    MK.write.foot("Keep it", { act: "quick-keep-ok", loadingLabel: how === "draft" ? "Saving…" : "Adding…", saying: how === "draft" ? "Saving the draft on GitHub: a few seconds." : "Saving it to your bank on GitHub: a few seconds." }), { blocking: M.adding });
};
MK.ACTIONS["quick-how"] = (v) => { M.form.quickHow = v; };
MK.ACTIONS["quick-keep-ok"] = () => MK.afterSaving(() => {
  const q = MK.q(M.questionId) || MK.q("u0702");
  M.quickKept = M.form.quickHow || "bank"; M.dialog = null; M.st.question = "quickkept";
  const words = M.quickKept === "draft" ? "Saved as a draft." : `Added to your bank as version ${q.v + 1}.`;
  MK.toast(words, { done: true, ...(M.quickKept === "bank" && MK.linked(q.bank) ? { action: "Send to Moodle", act: "go", arg: "moodle-send" } : {}) });
});

function planner(q, st, shownV) {
  if (!M.chatOpen) return "";
  // A conversation reattached from My conversations: ended, crashed, or held by another tab (conversations.js).
  const past = MK.convPanel && MK.convPanel(q, st);
  if (past) return C.assistant({ close: "close-chat", body: past.body, foot: past.foot, peek: past.peek });
  if (!M.hasAiKey || st === "nokey") {
    return C.assistant({ close: "close-chat", body: "",
      foot: C.composer({ locked: `<p><b>The assistants need an AI key.</b> Everything else here works without one.</p><div>${C.btn("Add an AI key", { size: "sm", icon: "key", href: "#settings-ai" })}</div>` }) });
  }
  const qc = QUICK[q.id];
  const quick = qc && QUICK_STATES.includes(st);
  // On a tablet the folded chat still says a quick change is there (its Keep it is inside).
  const peek = quick && st !== "quickkept" ? { icon: st === "quick" ? "clock" : "spark", text: st === "quick" ? "Quick change: checking with STACK…" : "Quick change ready: keep it or undo it" } : null;
  return C.assistant({
    close: "close-chat",
    peek,
    body: quick ? quickConversation(q, st, qc) : MK.C.note("A blank chat. Opening this page sent and billed nothing (standing rule, 2026-09-29). What travels with your next message: the question you're looking at (its chip; × removes it) and any request you tick. On this question, a small request becomes a quick change."),
    composer: { key: "q", working: st === "quick", stopAct: "quick-stop", looking: M.form.dropLooking ? null : `${q.title} · version ${shownV || q.v || 1}`, requests: quick ? [] : MK.requestsAbout(q.id), placeholder: "Ask for a change to this question…" },
  });
}

MK.SCREENS.question = {
  title: "A question",
  states: [["normal", "Normal"], ["loading", "Loading"], ["notbuild", "Doesn't build"], ["down", "STACK down"], ["older", "Older version"], ["warn", "Own answer marked down"], ["nokey", "No AI key"], ["flag", "Someone's on it"], ["quick", "Quick change: working"], ["quickready", "Quick change: ready"], ["quickkept", "Quick change: kept"], ["waking", "STACK waking up"],
    // My conversations: like the quick change, these work on any question (conversations.js draws them).
    ["pastconv", "An ended conversation"], ["crashed", "Conversation stopped: server restarted"], ["moved", "Open in another tab"]],
  render() {
    const q = MK.q(M.questionId) || MK.q("u0702");
    if (q.bank !== M.bankId) M.bankId = q.bank;
    let st = MK.state("question");
    const qc = QUICK[q.id];
    if (QUICK_STATES.includes(st) && !qc) st = "normal"; // the quick change example lives on one question
    const sampleKey = q.sample || null;
    const sample = sampleKey && MK.samples[sampleKey];
    const linked = !!MK.data.banks[q.bank].link;

    // Its description (plan §3.5: what it is meant to test), from STACK's "Question description" field.
    // A real bank's question read before that field was extracted says nothing rather than "none".
    const descLine = q.description ? `<p class="muted small prose">${esc(q.description)}</p>` : q.real && q.description === undefined ? "" : '<p class="muted small">No description yet</p>';
    const s = standing(q, st);
    const vNow = s.v || 1; // the bank's current version, counting one just added from this page
    const openDraft = q.draft && !s.ownAdded;
    // An older version needs one before it: on a one-version question the state falls back to normal.
    if (st === "older" && vNow < 2) st = "normal";
    // The version shown: the one picked in the version menu, else version 2 (or the one before the current).
    const picked = M.pickedVersion && M.pickedVersion.id === q.id && M.pickedVersion.v < vNow ? M.pickedVersion.v : null;
    const shownV = st === "older" ? picked || Math.min(2, vNow - 1) : vNow;
    const versionMenu = C.menu("versions", [
      ...(openDraft ? [{ text: `Draft · ${q.draft.by === "you" ? "you" : MK.data.people[q.draft.by].name} · saved ${q.draft.saved}`, hint: "not in your bank yet", act: "toast", arg: "Opened the draft (preview only)." }, "sep"] : []),
      ...(s.quickDraft ? [{ text: "Draft · you · saved just now", hint: "not in your bank yet", act: "toast", arg: "Opened the draft (preview only)." }, "sep"] : []),
      ...Array.from({ length: vNow }, (_, i) => vNow - i).map((v) => ({ text: `Version ${v}${v === vNow ? " · current" : ""}`, hint: v === vNow ? (s.added ? "today" : q.date) : "", act: "pick-version", arg: v })),
      "sep", { text: "Versions and compare", icon: "layout", href: `#versions-${q.id}` },
    ]);
    const moreMenu = C.menu("qmore", [
      { text: "Edit it myself", icon: "edit", href: `#edit-${q.id}` },
      { text: "Start working on this", icon: "flag", act: "start-working", arg: q.id },
      { text: "Versions and compare", icon: "layout", href: `#versions-${q.id}` },
      { text: linked ? "Download a file instead" : "Download for Moodle", icon: "download", act: "dialog", arg: "download" },
      ...(linked ? [{ text: "Open in Moodle", icon: "external", href: "https://moodle.your-school.example", external: true }] : []),
      "sep",
      // Moodle's consequences only for a question that is in Moodle (a linked bank, and sent at least once).
      { text: "Rename", act: "toast", arg: MK.inMoodle(q) ? "Renaming changes the name only: it stays the same Moodle question, and the new name arrives at the next send." : "Renamed." },
      { text: "Move to category…", act: "toast", arg: MK.inMoodle(q) ? "This question is already in Moodle: moving it makes a new Moodle question. You'd be asked first." : `Moved to another category. ${MK.linked(q.bank) ? "Moodle gets it there at your next send." : ""}`.trim() },
      { text: "Show on GitHub", icon: "external", href: "https://github.com", external: true },
      { text: "Remove from bank…", danger: true, act: "dialog", arg: "remove-from-bank" },
    ], { right: true });
    shownCurrent = vNow;
    const versionLabel = st === "older" ? `Version ${shownV} of ${vNow}` : s.v ? `Version ${s.v} of ${s.v} · current` : "Not in a bank version yet";
    const flagged = q.draft && q.draft.by !== "you" && !M.continued[q.id];
    const flag = (st === "flag" || flagged) && q.draft && q.draft.by !== "you"
      ? `<div class="flag-strip" role="status">${icon("flag")}<span class="grow"><b>${esc(MK.data.people[q.draft.by].name)} has been working on this since ${esc(q.draft.since)}.</b> Their draft: “${esc(q.draft.note)}”.</span>${C.btn(`Ask ${MK.data.people[q.draft.by].name}`, { size: "sm", href: "https://github.com", external: true })}${C.btn("Continue anyway", { size: "sm", act: "continue-anyway", arg: q.id })}</div>`
      : M.continued[q.id] && q.draft ? `<div class="flag-strip flag-strip--quiet">${icon("flag")}<span>You and ${esc(MK.data.people[q.draft.by].name)} are working on it.</span></div>`
        : M.claimed[q.id] ? `<div class="flag-strip flag-strip--quiet">${C.workFlag("you", "today")}</div>` : "";
    const older = st === "older" ? `<div class="version-bar" role="status">${icon("clock")}<span class="grow">You're looking at version ${shownV}, not the current one.</span>${C.btn("Go to current", { size: "sm", act: "mk-state", arg: "normal" })}${C.btn("Make this the current version again", { size: "sm", act: "toast", arg: `That makes a draft with version ${shownV}'s content; Add to bank makes it current.` })}</div>` : "";
    const tech = M.techNames ? `<span class="tech">top/${esc(q.cat)}/${esc(q.title.replace(/[^\w]+/g, "-"))}.xml · commit 4f2a9c1</span>` : "";
    // The badge says what the road says: the version just added, or a draft beside the bank's version (as on the list's row).
    const badge = s.added ? C.badge(`In your bank · v${vNow}`, "success") : s.quickDraft || openDraft ? `${C.versionBadge(q)} ${C.badge("Draft open", "draft")}` : C.versionBadge(q);
    const chatBtn = M.chatOpen || M.arrangement === "conversation" ? "" : C.btn("Ask the AI author", { icon: "spark", act: "open-chat", focusKey: "chat-open" });
    // One head (decision 45): the version button only when there is something to pick
    // (otherwise Versions and compare stays in More); the languages only when the bank mixes them.
    const versionBtn = vNow > 1 || openDraft || s.quickDraft || st === "older"
      ? `<div class="popover-anchor">${C.btn(versionLabel, { size: "sm", icon: "clock", act: "toggle-menu", arg: "versions", expanded: M.openMenu === "versions", haspopup: "menu" })}${versionMenu}</div>` : "";
    const langs = MK.bankMixesLangs(q.bank) ? `<span class="muted small">${esc(q.langs)}</span>` : "";
    // A road unlike the AI author's to Moodle is a best guess: one slim flag directly under it.
    const road = roadFor(q, st);
    const primary = primaryFor(q, st);
    // A question already in a bank nothing uses yet would get a road of one dot, "In your bank",
    // and a flag explaining it: the badge already says so, so neither shows (final review, 2026-10-07).
    const lone = road.made === "bank" && road.end === "" && !primary;
    const roadFlag = lone ? "" : MK.roadFlag(road.made, road.end);
    const head = `<div class="qhead-bar">${C.back("#questions", "Questions")}
      <div class="qtitle-row"><div class="page-head__title"><h1 class="t-h1">${esc(q.title)}</h1><div class="row-s">${badge}${q.idn ? `<span class="muted small">${esc(q.idn)}</span>` : '<span class="muted small">no idnumber</span>'}${langs}${C.tags(q.tags, { inline: true })}${tech}</div>${descLine}</div>
        <div class="btn-group">${C.btn("Edit", { icon: "edit", href: `#edit-${q.id}` })}${chatBtn}${versionBtn}
        <div class="popover-anchor">${C.iconBtn("more", "More actions", { act: "toggle-menu", arg: "qmore", expanded: M.openMenu === "qmore" })}${moreMenu}</div></div></div>
      ${lone ? "" : `<div class="road-row">${road.html}${primary}</div>`}${roadFlag}${flag}${older}</div>`;

    let previewHtml, cardsPreview;
    if (!sample) {
      previewHtml = `<section class="preview-frame"><div class="preview-frame__bar"><span class="eyebrow">Try it as a student</span></div><div class="preview-frame__body">${C.empty("The mockup has no preview of this one.", `Six reference questions have a full, STACK-rendered preview here: ${["u0702", "u0908", "u0613", "u0308", "venn"].map((k) => C.link(MK.q(k).title, `#q-${k}`)).join(", ")}.`)}</div></section>`;
      cardsPreview = previewHtml;
    } else {
      const pstate = st === "loading" ? "loading" : st === "waking" ? "waking" : st === "notbuild" ? "error" : st === "down" ? "down" : "";
      // Doesn't build: the version on screen is the bank's current one (an older one says so in its bar).
      const opts = { state: pstate, error: MK.samples.errors.u0908Edit.message, qid: q.id, currentVersion: st === "notbuild" ? vNow : 0 };
      if (st === "quick") { opts.dim = true; opts.banner = `<p class="stack-validation small" role="status">The AI author is changing the ${esc(qc.where.charAt(0).toLowerCase() + qc.where.slice(1))}…</p>`; }
      if (st === "quickready") opts.banner = `<p class="stack-validation small" role="status"><b>The AI author's change, not kept yet.</b> Keep it or undo it in the chat.</p>`;
      previewHtml = C.preview(st === "quickready" || st === "quickkept" ? quickSampleKey(sampleKey, qc) : sampleKey, opts);
      cardsPreview = previewHtml;
    }
    const solution = sample && MK.renderOf(sample).solution;
    const solutionFold = sample ? `<details class="fold"><summary>Worked solution <span class="fold__sum">what students see after answering</span></summary><div class="fold__body que">${solution}${q.id === "u0908" ? C.note("Real problem in the reference copy, measured on STACK: the worked solution and the question note use e1, e2, e3, which the question variables never define, so students see the bare symbols e₁, e₂, e₃ where the vectors q₁, q₂, q₃ should be. Flagged to Michele, not fixed.") : ""}</div></details>` : "";
    const teacherFold = sample ? `<details class="fold" ${st === "warn" || M.teacherOpen ? "open" : ""}><summary>Teacher's view <span class="fold__sum">variant number, note, teacher's answers and marks</span></summary><div class="fold__body">${teacherView(q, sample, st)}</div></details>` : "";
    // Own answer marked down: the warning sits between the road and the preview, seen first.
    const warnTop = st === "warn" ? markedDownWarning(q, sample) : "";
    const main = `${warnTop}${previewHtml}<div class="folds">${solutionFold}${teacherFold}</div>
      ${q.real ? C.note(`A real question from your bank <code>${esc(sample ? sample.source : q.path)}</code>, variant ${sample ? sample.seed : "-"}, rendered on the local STACK-API when the mockup was built. Not marked: Check says so. Version count and date: the folder's git history. Shown as it is (its penalty: ${esc(sample ? sample.sourcePenalty : "-")}).`) : ""}
      ${q.real ? "" : C.note(`Content: <code>${esc(sample ? sample.source : "")}</code>, variant ${sample ? sample.seed : "-"}, rendered and marked on STACK (local STACK-API, 2026-10-04). Shown with the house rules: penalty 0 (the source says ${esc(sample ? sample.sourcePenalty : "-")}). Type an answer and press Check: the mockup shows STACK's measured mark for the answers it checked, and says so otherwise.`)}`;

    const assistant = planner(q, st, shownV);
    // Conversation-first: the question as cards beside a wide chat.
    const cards = `${warnTop}${cardsPreview}
      ${sample && sample.fields.some((f) => f.prt) ? qcard("How it's marked", `<ul class="fact-list">${sample.fields.filter((f) => f.prt).map((f) => `<li>${icon("tree")}<span><b>${esc(f.prt.name)}</b>: ${f.prt.nodes.length} ${f.prt.nodes.length === 1 ? "node" : "nodes"} (${f.prt.nodes.map((n) => esc(n.test)).join(", ")})</span></li>`).join("")}</ul>`, C.btn("Open in the editor", { size: "sm", kind: "quiet", href: `#edit-${q.id}` })) : ""}
      ${sample && sample.tests.cases.length ? `<details class="fold qcard"><summary>Question tests (${sample.tests.cases.length}) <span class="fold__sum">${sample.tests.cases.filter((c) => c.passed).length} of ${sample.tests.cases.length} as expected</span></summary><div class="fold__body small">${sample.fields.filter((f) => f.qtest).map((f, i) => `<p>${i + 1}. ${esc(f.qtest.description || "")}</p>`).join("")}</div></details>` : ""}
      ${sample ? `<div class="folds">${teacherFold}</div>` : ""}`;
    const convQuick = qc && QUICK_STATES.includes(st);
    const past = MK.convPanel && MK.convPanel(q, st);
    const convAssistant = past ? C.assistant({ body: past.body, foot: past.foot, peek: past.peek }) : M.hasAiKey && st !== "nokey" ? C.assistant({
      // A blank chat, as in the guided arrangement: no greeting (decision 45).
      body: convQuick ? quickConversation(q, st, qc) : MK.C.note("Conversation-first (plan 3.6, Michele's possible direction): one editor page that also works purely through the AI. Everything the form does can be asked for here, and the cards on the right follow. A blank chat, with no greeting: opening the page sent and billed nothing."),
      composer: { key: "q", working: st === "quick", stopAct: "quick-stop", looking: `${q.title} · version ${shownV}`, requests: convQuick ? [] : MK.requestsAbout(q.id) },
    }) : null;
    return MK.questionLayout({ head, main, assistant, cards, convAssistant });
  },
};
/* The current version the page last showed (one more than the data's after an add from the page). */
let shownCurrent = 1;
MK.ACTIONS["pick-version"] = (v) => { M.openMenu = null; M.pickedVersion = { id: M.questionId, v: +v }; if (+v !== shownCurrent) M.st.question = "older"; else if (MK.state("question") === "older") M.st.question = "normal"; };
MK.ACTIONS["continue-anyway"] = (id) => { M.continued[id] = true; M.st.question = "normal"; MK.toast("You've joined the draft. Anna can see you're on it too.", { done: true }); };
MK.ACTIONS["drop-looking"] = () => { M.form.dropLooking = true; };
MK.ACTIONS["attach-material"] = () => { M.dialog = { id: "attach-material" }; };

/* ---------- Preview interaction: typing, Check, fill in, start again ---------- */
MK.ACTIONS["preview-type"] = (_, el) => {
  const pk = el.dataset.pa, name = el.dataset.name;
  const a = (M.previewAnswers[pk] = M.previewAnswers[pk] || {});
  const sub = /^(\w+?)_sub_(\d+)_(\d+)$/.exec(name);
  if (sub) { a[sub[1]] = a[sub[1]] || {}; a[sub[1]][`${sub[2]}_${sub[3]}`] = el.value; }
  else if (el.type === "checkbox") { const [base, v] = name.split(/_(?=\d+$)/); a[base] = a[base] || {}; a[base][v] = el.checked; }
  else a[name] = el.value;
  delete M.previewResult[pk];
};
const norm = (s) => String(s ?? "").replace(/\s+/g, "").replace(/\*\*/g, "^").toLowerCase();
MK.ACTIONS["preview-check"] = (pk) => {
  const key = pk.split(":")[0];
  const sample = MK.samples[key];
  const typed = M.previewAnswers[pk] || {};
  const flat = {};
  Object.entries(typed).forEach(([name, v]) => {
    if (v && typeof v === "object") Object.entries(v).forEach(([cell, x]) => { if (/^\d+_\d+$/.test(cell)) flat[`${name}_sub_${cell}`] = x; else if (x) flat[`${name}_${cell}`] = cell; });
    else flat[name] = v;
  });
  // Grade per tree: a tree's mark is measured if some graded set matches the answers that tree reads.
  const prts = {}; let known = true;
  const prtNames = Object.keys((sample.grades[0] || { scores: {} }).scores).filter((k) => k !== "total");
  for (const prt of prtNames) {
    const match = sample.grades.find((g) => { const keys = Object.keys(g.answers).filter((k) => keyReadBy(k, prt, sample)); return keys.length && keys.every((k) => norm(g.answers[k]) === norm(flat[k])) && Object.keys(flat).filter((k) => keyReadBy(k, prt, sample) && flat[k] !== "" && flat[k] !== false).every((k) => k in g.answers); });
    if (match) prts[prt] = { ...match.prts[prt], score: match.scores[prt] };
    else known = false;
  }
  if (!known || !prtNames.length) {
    MK.announce("The mockup can't mark this answer.");
    if (!sample.grades.length) { M.previewResult[pk] = { unknown: true, none: true, known: [] }; return; }
    M.previewResult[pk] = { unknown: true, known: sample.grades.map((g) => Object.entries(g.answers).filter(([k]) => !/_sub_/.test(k)).map(([k, v]) => `${k}=${v}`).join(", ") || "the teacher's matrix").slice(0, 4) };
    return;
  }
  const total = prtNames.reduce((s, p) => s + prts[p].score, 0) / prtNames.length;
  M.previewResult[pk] = { prts, total };
  // The mark is read out once, when Check is pressed (the mark line itself is redrawn with the page).
  MK.announce(`Mark ${total.toFixed(2)} out of 1.00: ${total >= 1 ? "correct" : total > 0 ? "partially correct" : "incorrect"}.`);
};
/* Which answer keys a tree reads: trees named after their input (prt_ans1 <- ans1), else every input. */
function keyReadBy(answerKey, prt, sample) {
  const input = answerKey.replace(/_sub_\d+_\d+$/, "").replace(/_\d+$/, "");
  const names = Object.keys(MK.renderOf(sample).inputs);
  const owner = { prt_cc: "ans_cc", prt_choices: "ans_choices" }[prt] || (prt.startsWith("prt_") ? prt.slice(4) : null);
  return owner && names.includes(owner) ? input === owner : true;
}
MK.ACTIONS["preview-fill"] = (pk) => {
  const sample = MK.samples[pk.split(":")[0]];
  const a = (M.previewAnswers[pk] = {});
  Object.entries(MK.renderOf(sample).inputs).forEach(([name, info]) => {
    const s = info.sample || {};
    if (s[""] !== undefined) a[name] = s[""];
    else if (Object.keys(s).some((k) => k.startsWith("_sub_"))) { a[name] = {}; Object.keys(s).filter((k) => k.startsWith("_sub_")).forEach((k) => { const [, , r, c] = k.split("_"); a[name][`${r}_${c}`] = s[k]; }); }
    else { a[name] = {}; Object.keys(s).forEach((k) => { a[name][k.slice(1)] = true; }); }
  });
  delete M.previewResult[pk];
};
MK.ACTIONS["preview-reset"] = (pk) => { delete M.previewAnswers[pk]; delete M.previewResult[pk]; };
MK.ACTIONS["preview-lang"] = (lang) => { M.previewLang = lang; };
MK.ACTIONS.variant = () => { MK.toast("In the mockup each question has one variant, rendered on STACK."); };
const ASK_FIX = {
  fix: "Please fix this: STACK says the question variables don't parse.",
  marks: "Please fix this: my own correct answer gets 0.5, not full marks.",
};
MK.ACTIONS["ask-ai"] = (why) => { if (!M.hasAiKey) { MK.go("settings-ai"); return; } M.form["composer-q"] = ASK_FIX[why] || ASK_FIX.fix; M.st.question = "normal"; MK.toast("Your request is in the Planner's box. Nothing is sent until you press Send."); };
MK.ACTIONS["send-message"] = (key) => {
  const text = (M.form[`composer-${key}`] || "").trim();
  if (!text && !M.chatFiles.length) { M.composerError = key; M.focusNext = `#composer-${key}`; return; }
  M.composerError = null;
  if (MK.onSend && MK.onSend(key, text) !== undefined) { M.chatFiles = []; M.attached = null; return; }
  if (key === "q" && MK.quickSend(text)) return;
  if (key === "concierge" && MK.tidySend(text)) return;
  M.form[`composer-${key}`] = "";
  M.chatFiles = []; M.attached = null;
  MK.toast("In the mockup, messages here aren't sent. Try a quick change on “Determine a cartesian equation of the plane”, or the AI author story from request #14.");
};

/* ---------- Versions & compare ---------- */
MK.SCREENS.versions = {
  title: "Versions and compare",
  states: [["normal", "Normal"], ["loading", "Loading"], ["empty", "One version"], ["error", "Can't read"]],
  render() {
    const q = MK.q(M.questionId) || MK.q("u0908");
    let st = MK.state("versions");
    // The rows come from the question itself: a draft row only when it has one, its version count,
    // the current version's date. Only U09.08 (u0908) has its real history and diff in the mockup.
    const real = q.id === "u0908";
    const vCur = q.v || 1;
    const who = q.draft ? (q.draft.by === "you" ? "you" : MK.data.people[q.draft.by].name) : "";
    const NOTES = real ? { 5: "Gram-Schmidt regrade", 4: "Edited by hand: question text", 3: "Penalty 0 on every node", 2: "Question tests added" } : {};
    const DATES = real ? { 4: "19 Aug", 3: "17 Aug", 2: "30 Jul", 1: "28 Jul" } : {};
    const HASHES = ["4f2a9c1", "b81d2e0", "9a07c33", "51e6f2a", "0c3b9d4"];
    const rows = [
      ...(q.draft ? [{ v: `Draft · ${who} · saved ${q.draft.saved}`, note: q.draft.note, extra: "not in your bank yet", tech: `question/${q.id}` }] : []),
      ...Array.from({ length: vCur }, (_, i) => vCur - i).map((n, i) => ({
        v: `Version ${n}${n === vCur ? ` · current · ${q.date}` : DATES[n] ? ` · ${DATES[n]}` : ""}`,
        note: NOTES[n] || (n === 1 ? "Added to the bank" : ""),
        extra: "", tech: HASHES[i % HASHES.length], ticked: n >= vCur - 1 && vCur > 1,
      })),
    ];
    // One version and no draft: there is nothing to compare, so the page is its "One version" state.
    if (st === "normal" && rows.length < 2) st = "empty";
    const diff = real
      ? `<section class="card stack"><h2 class="t-h2">Version 4 → version 5</h2>
        <div><div class="diff-line"><span><b>Potential response tree prt_ans1 › Node 4 › SAns</b></span><span><span class="diff-del">col2_ok</span> → <span class="diff-add">col12_ok</span></span></div>
        <div class="diff-line"><span><b>Question tests</b></span><span><span class="diff-sign">+</span> test 4 “Orthonormal frame NOT contained in V…”</span></div>
        <div class="diff-line"><span>Question variables · Question text · General feedback</span><span class="muted">unchanged</span></div></div>
        <div class="btn-group">${C.btn("Show the XML difference", { kind: "quiet", act: "toast", arg: "The raw XML difference opens read-only." })}${C.btn("Make version 4 the current version again", { act: "toast", arg: "That makes a draft with version 4's content; Add to bank makes it current." })}</div></section>`
      : vCur > 1 ? `<section class="card stack"><h2 class="t-h2">Version ${vCur - 1} → version ${vCur}</h2>
        <p class="muted small">What changed between the two picked versions, part by part.</p>
        ${C.note(`The mockup has a real comparison only for ${C.link(MK.q("u0908").title, "#versions-u0908")}; nothing is made up for this question.`, { always: true })}</section>` : "";
    let body;
    if (st === "loading") body = `<p class="row-s muted" role="status"><span class="spinner" aria-hidden="true"></span>Reading the history…</p>${C.skeletonRows(4)}`;
    else if (st === "error") body = C.errorCard("We couldn't read this question's history from GitHub.", "Nothing was changed.", C.btn("Try again", { act: "mk-state", arg: "normal" }));
    else if (st === "empty") body = C.empty("This question has one version so far.", "Every time a draft is added to the bank, a new version appears here. Pick two to compare them.");
    else body = `<div class="table-wrap"><table class="dtable"><caption class="sr-only">Versions of this question</caption><thead><tr><th scope="col"><span class="sr-only">Pick</span></th><th scope="col">Version</th><th scope="col">Note</th><th scope="col"></th></tr></thead><tbody>
      ${rows.map((r) => `<tr><td><input type="checkbox" aria-label="Pick ${esc(r.v)}" ${r.ticked ? "checked" : ""} style="width:18px;height:18px;accent-color:var(--accent)"></td><td><b>${esc(r.v)}</b>${M.techNames ? `<br><span class="tech">${esc(r.tech)}</span>` : ""}</td><td class="wrap">${r.note ? `“${esc(r.note)}”` : '<span class="muted">No note</span>'} ${r.extra ? `<span class="muted small">${esc(r.extra)}</span>` : ""}</td><td>${C.btn("Open", { size: "sm", href: `#q-${q.id}` })}</td></tr>`).join("")}</tbody></table></div>
      <div class="row">${C.btn("Compare", { kind: "primary" })}<span class="muted small">${rows.filter((r) => r.ticked).length} picked</span></div>
      ${diff}`;
    return `<div class="page page--narrow">${C.back(`#q-${q.id}`, q.title || "The question")}
      <div class="page-head"><div class="page-head__title"><h1 class="t-h1">Versions</h1><p class="muted">${esc(q.title)}</p></div></div>${body}
      ${C.note(real ? "Version notes and the diff are illustrative (test 4's description is U09.08's real QTEST 4). The diff speaks Moodle's terms; the raw XML is read-only, one click away (no editable XML view: Michele, 2026-09-30)."
        : "The version count and the current version's date are the question's own; older versions carry no note in the mockup.")}</div>`;
  },
};

/* ---------- Download for Moodle (the fallback on a linked bank; an action, never a road step, on any other) ----------
   arg: none = the question on screen; "selected" = the questions ticked in the list (its bulk bar);
   "bank" = every question in the bank you're in (from the Moodle pages). The bank, and so whether it is
   linked, is always the questions' own, never another page's. */
const slug = (t) => t.replace(/[^\w]+/g, "-").toLowerCase().replace(/^-+|-+$/g, "");
const downloadable = (q) => !["only", "removed"].includes(q.moodle) && !(q.story && !M.story.addedToBank && !(M.handAdded || {})[q.id]);
function downloadSet(arg) {
  if (arg === "selected") return MK.data.questions.filter((q) => q.bank === M.bankId && M.selected[q.id] && downloadable(q));
  if (arg === "bank") return MK.data.questions.filter((q) => q.bank === M.bankId && downloadable(q));
  return [MK.q(M.questionId) || MK.q("u0702")];
}
MK.DIALOGS.download = (arg) => {
  const qs = downloadSet(arg);
  const one = qs.length === 1 && !arg;
  const bankId = one ? qs[0].bank : M.bankId;
  const linked = MK.linked(bankId);
  const bad = M.form.downloadBad;
  const first = qs[0];
  if (!first) return C.dialog("Download for Moodle", C.empty("No questions to download.", "Tick the questions you want in the list first. Nothing was downloaded.", C.btn("Back to the list", { href: "#questions", act: "close-dialog" })), C.btn("Close", { act: "close-dialog" }));
  // One file either way: Moodle's import takes several questions in one Moodle XML file.
  const file = one ? `${slug(first.title)}.xml` : `${slug(MK.data.banks[bankId].name)}-${MK.plural(qs.length, "question").replace(" ", "-")}.xml`;
  const what = one ? `version ${first.v || 1}, the current one` : `${MK.plural(qs.length, "question")}, each at its current version`;
  // Downloaded before (this session): importing again adds a second question in Moodle, beside the
  // first, and quizzes keep the old one (Trieste re-import, 2026-09-08). Moodle's core import always makes
  // a new question, and drops an imported ID number when the category already has it; a deleted question
  // a quiz uses is only hidden and keeps its ID number, so only moving the old one frees it.
  const before = qs.filter((q) => M.downloaded[q.id]);
  const again = !before.length ? "" : C.banner("warning", one
    ? `You downloaded version ${M.downloaded[first.id]} before. If you imported it, importing this file adds a second question beside it, and your quizzes keep using the old one. First move the old one to another category (hiding or deleting it isn't enough)${first.idn ? `, or Moodle quietly drops this one's ID number ${esc(first.idn)}` : ""}. Then swap the new one into your quizzes.`
    : `${before.length} of these ${before.length === 1 ? "was" : "were"} downloaded before. Importing ${before.length === 1 ? "it" : "them"} again adds a second copy beside the first, and your quizzes keep using the old ones. First move the old ones to another category (hiding or deleting isn't enough), or Moodle quietly drops the new ones' ID numbers.`);
  const list = one ? "" : `<ul class="small">${qs.slice(0, 6).map((q) => `<li>${esc(q.title)} <span class="muted">· version ${q.v || 1}</span></li>`).join("")}${qs.length > 6 ? `<li class="muted">and ${qs.length - 6} more</li>` : ""}</ul>`;
  return C.dialog("Download for Moodle", `
    ${linked ? C.banner("warning", `This bank is linked to Moodle. A downloaded file imported by hand becomes a <b>separate</b> question in Moodle. ${C.link("Send to Moodle instead", "#moodle-send", { act: "close-dialog" })}`) : ""}
    ${again}
    ${list}
    <p>Before you download, we looked for problems Moodle would trip on:</p>
    ${bad ? `<div class="err-card"><p class="err-card__title">${icon("alert")}<span>${one ? "An" : `${esc(first.title)}: an`} answer box has no place to show how STACK read the answer. Moodle refuses such a question on import.</span></p>${M.techNames ? `<p class="small"><span class="tech">ans2 has no [[validation:ans2]] tag</span></p>` : ""}${one ? "" : `<p class="small">Nothing was downloaded. Fix it, or untick it and download the other ${qs.length - 1}.</p>`}<div class="btn-group">${C.btn("Add it for me", { size: "sm", href: `#edit-${first.id}`, act: "close-dialog" })}${C.btn("Go there", { size: "sm", kind: "quiet", href: `#edit-${first.id}`, act: "close-dialog" })}</div>${C.note(`Illustrative: every reference question shown here has a place for each answer box to show how STACK read it${M.techNames ? ' <span class="tech">[[validation:x]]</span>' : ""}. The check itself is a real need: the local STACK engine doesn't catch a missing one, Moodle does.`)}</div>`
      : `<ul class="fact-list"><li><span class="ok">${icon("check")}</span>Every answer box${one ? "" : " in each question"} shows how STACK read the answer</li><li><span class="ok">${icon("check")}</span>${one ? "It builds" : "Every one builds"} in STACK</li><li><span class="ok">${icon("check")}</span>Written in the full form: every setting spelled out, so Moodle can't fill anything in with its own defaults</li></ul>`}
    <div class="card spread"><span class="row-s">${icon("file")}<span><b>${esc(file)}</b><br><span class="muted small">${what}</span></span></span>${C.btn("Download", { kind: "primary", icon: "download", act: "do-download", arg: one ? "" : qs.length, disabled: !!bad })}</div>
    <div class="stack-s"><p class="label">Then, in Moodle:</p><ol class="small"><li>Open your import page ${C.link("Open my Moodle import page", "https://moodle.your-school.example/question/bank/importquestions/", { external: true })}</li><li>Choose “Moodle XML format”.</li><li>Pick the category to import into: the file doesn't name one.</li><li>Drop this file in and press Import.</li></ol></div>
    ${!linked ? `<p class="muted small">Does your Moodle have the Gitsync plugin? Then you can send questions straight to your course and bring changes back. ${C.link("How it works", "#settings-moodle", { act: "close-dialog" })}</p>` : ""}
    ${C.note(`${C.check("dl-bad", "Mockup: show the check failing", { checked: !!bad, act: "toggle-download-bad" })}${one ? C.check("dl-before", "Mockup: downloaded before", { checked: !!M.downloaded[first.id], act: "toggle-download-before", arg: first.id }) : ""}`, { always: true })}`,
    C.btn("Done", { act: "close-dialog" }), { wide: true });
};
MK.DIALOGS["download-selected"] = () => MK.DIALOGS.download("selected");
MK.ACTIONS["toggle-download-bad"] = () => { M.form.downloadBad = !M.form.downloadBad; };
MK.ACTIONS["toggle-download-before"] = (id) => { if (M.downloaded[id]) delete M.downloaded[id]; else M.downloaded[id] = (MK.q(id) || {}).v || 1; };
/* Download: remember each question's version (for the repeat-import warning). The road doesn't change:
   a download is an action, never a road step; on a linked bank the file is a separate Moodle question. */
MK.ACTIONS["do-download"] = (n) => {
  const qs = downloadSet(M.dialog && M.dialog.arg);
  qs.forEach((q) => { M.downloaded[q.id] = q.v || 1; });
  const linked = qs[0] && MK.linked(qs[0].bank);
  M.dialog = null;
  MK.toast(n ? `Downloaded ${n} questions in one file. Import it on your Moodle import page.`
    : linked ? `Downloaded version ${qs[0].v || 1}. Imported by hand, it becomes a separate question in Moodle, not linked to this one.`
      : `Downloaded version ${(qs[0] && qs[0].v) || 1}. Import it on your Moodle import page.`, { done: true });
};
/* Remove from bank: Moodle comes into it only for a question that is in Moodle. */
MK.DIALOGS["remove-from-bank"] = () => {
  const q = MK.q(M.questionId) || MK.q("u0702");
  return C.dialog("Remove this question from your bank?", `<p>It leaves your bank's current versions; its history stays.</p>${MK.inMoodle(q) ? "<p>It's in Moodle too. Moodle keeps it until you remove it there: after your next send we'll ask you. Nothing is deleted in Moodle without your say.</p>" : ""}`,
    `${C.btn("Cancel", { act: "close-dialog" })}${C.btn("Remove from bank", { kind: "danger", act: "done", arg: "Removed from the bank as a draft: Add to bank makes it final." })}`, { alert: true });
};
})();
