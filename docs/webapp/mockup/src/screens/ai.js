/* ai.js: + New question (two roads), and the AI author's road:
   plan conversation -> build (progress, thinking, Stop) -> review (marks to
   confirm, buttons for clear-cut decisions, "Ask for changes" as chat).
   The story follows request #14, or a + New question start with the author's own words. Its drafts are the real reference question
   (quadratic_factoring.xml, variant 6): Draft 1 marks with AlgEquiv, which
   STACK measured giving full marks to the unfactorised x^2+2x-15; Draft 2
   marks with FacForm, measured giving it 0. */
"use strict";
(() => {
const { esc, icon, C, M } = MK;
const S = () => M.story;
const TITLE = "Factorise a monic quadratic (randomised)";
const REQUEST = () => MK.data.requests.find((r) => r.n === 14);
/* The story's question lives in the bank it was started in, set when the author starts it (by request,
   New question or the blank form), so its road, toasts and receipt follow that bank's real uses. */
const SQ = () => MK.q("quad");
const storyLinked = () => MK.linked(SQ().bank);
/* Where the story started: "Start working on this" on request #14 (no origin given), or
   + New question (origin { kind: "new", text, cat, langs }: the author's own words, category and
   languages). A New question start claims no request: nobody asked for one to be touched. */
MK.placeStory = (origin) => {
  S().origin = origin || { kind: "request" };
  const q = SQ();
  q.bank = M.bankId;
  // Request #14 asks for Warm-up, made new in a bank that has none (as the form's "+ New category…" would).
  const cat = origin && origin.cat && origin.cat !== "new" ? origin.cat : "Warm-up";
  const cats = (MK.data.categories[q.bank] = MK.data.categories[q.bank] || []);
  if (!cats.includes(cat)) cats.push(cat);
  q.cat = cat;
};
const fromNew = () => !!S().origin && S().origin.kind === "new";
// A description other than the quadratic's: the Planner's scripted replies below are that story's.
const offStory = () => fromNew() && S().origin.text.trim() !== REQUEST().body.trim();
const langNames = () => {
  const langs = fromNew() && S().origin.langs.length ? S().origin.langs : ["en"];
  return langs.map((c) => (MK.LANGS.find(([k]) => k === c) || [c, c])[1]).join(", ");
};

/* The category a new question starts in: for an exercise from the book, the one its topic's
   questions already sit in; otherwise the story's Warm-up, on the bank that has it. When there
   is none, nothing is chosen for the author (never a category of another bank): they pick one. */
MK.startCategory = () => {
  const cats = MK.data.categories[M.bankId] || [];
  const pick = M.fromBook ? (MK.bookCategory ? MK.bookCategory(M.fromBook) : "") : "Warm-up";
  return cats.includes(pick) ? pick : "";
};
/* The category select of a new question: "Choose a category" first while none is chosen. */
MK.categoryOptions = (chosen, o = {}) => [...(chosen ? [] : [["", "Choose a category", { disabled: true }]]), ...(MK.data.categories[M.bankId] || []).map((c) => [c, c]), ...(o.withNew ? [["new", "+ New category…"]] : [])];

/* ---------- + New question: two roads ---------- */
MK.SCREENS.new = {
  title: "New question",
  states: [["choose", "Write it myself"], ["ai", "With the AI author"], ["draftfail", "Couldn't make the draft"], ["nokey", "No AI key"], ["frombook", "From the book"]],
  render() {
    let st = MK.state("new");
    // From the book (textbook.js): an exercise came along; the roads are the same.
    if (st === "frombook") { M.fromBook = M.fromBook || "exercise-ci-one-mean-lung-capacity-in-children"; st = M.hasAiKey ? "ai" : "choose"; }
    if (st === "normal") st = M.hasAiKey ? "ai" : "choose";
    // "Couldn't make the draft": the AI road, with what was described still in the box.
    if (st === "draftfail") { M.form.describe = M.form.describe || REQUEST().body; }
    const noKey = st === "nokey" || !M.hasAiKey;
    const road = (st === "ai" || st === "draftfail") && !noKey ? "ai" : "write";
    const linked = !!MK.data.banks[M.bankId].link;
    const cards = C.choiceCards("road", [
      { id: "write", title: "Write it myself", text: "A blank form shaped like Moodle's, or a copy of a question you have. Live preview and STACK checks as you go. No AI key needed, nothing charged." },
      { id: "ai", title: "Write it with the AI author", text: noKey ? "Needs an AI key: add one in Settings. Everything else works without one." : "Describe it in your own words. The Planner asks what's unclear, shows you a plan, and the AI author builds it when you say so." },
    ], road, { act: "new-road", label: "How do you want to write it?" });
    const writeOpts = `<fieldset class="stack-s" style="border:0;padding:0;margin:0"><legend class="label">Start from</legend>
      <label class="check"><input type="radio" name="start-from" checked><span>A blank question</span></label>
      <label class="check"><input type="radio" name="start-from"><span>A copy of ${C.select("copy-of", MK.data.questions.filter((q) => q.bank === M.bankId && q.sample).map((q) => [q.id, q.title]), { size: "sm", label: "Question to copy" })}</span></label></fieldset>`;
    const aiOpts = `<div class="field describe-box"><label class="label" for="describe">What question do you want?</label><p class="hint">Write it the way you'd explain it to a colleague, or attach a screenshot or file to make it from. The Planner asks about anything unclear before anything is written.</p>
      ${C.textarea("describe", { model: "describe", rows: 5, placeholder: "For example: students factorise a monic quadratic with two random whole-number roots…" })}</div>
      ${M.fromBook ? "" : `<div class="stack-s"><span class="small muted">Ideas (they fill the box; nothing starts):</span><div class="row-s">${[REQUEST().body, "Use Gram-Schmidt to find an orthonormal basis of a span in R^4, as one matrix", "Cartesian equation of a plane through P, parallel to a given plane, plus a concept check"].map((t, i) => `<button type="button" class="idea-btn" data-act="fill-describe" data-arg="${esc(t)}">${esc(["Factorise a monic quadratic", "Gram-Schmidt in R^4", "A plane through P"][i])}</button>`).join("")}</div></div>`}
      <div class="row-s">${C.attachButtons("describe")}${C.fileChips()}</div>`;
    const chosenCat = M.form.newCat || MK.startCategory();
    const catHint = [!chosenCat && M.fromBook ? "No question on this exercise's topic is in your bank yet: choose its category, or make a new one." : !chosenCat ? "Choose where it goes in your bank." : "",
      linked ? `It goes to Moodle's <b>${esc(MK.data.banks[M.bankId].link.moodleBank)}</b> when you send.` : ""].filter(Boolean).join(" ");
    const common = `<div class="grid-form">${C.field("Category", C.select("new-cat", MK.categoryOptions(chosenCat, { withNew: true }), { act: "new-cat", value: chosenCat }), { for: "new-cat", hint: catHint })}
      <div class="field"><span class="label" id="new-lang-label">Languages</span>${C.langChecks("new-lang", "Languages of the new question", M.form.newLangs || ["en"])}</div></div>
      <details class="fold fold--boxed"><summary>More: idnumber, tags</summary><div class="fold__body grid-form">${C.field("idnumber", C.input("new-idn", { placeholder: "TS.AL.U1.01" }), { for: "new-idn", optional: true })}${C.field("Tags", C.input("new-tags", { placeholder: "warm-up, factorising" }), { for: "new-tags", optional: true })}</div></details>`;
    const describeEmpty = !(M.form.describe || "").trim() && !M.chatFiles.length && !M.attached;
    const startWhy = describeEmpty ? "Describe the question first" : !chosenCat ? "Choose a category first" : "";
    const footer = road === "ai"
      ? `${M.writeError || st === "draftfail" ? C.errorCard("We couldn't make the draft: GitHub refused the change.", "Nothing was created and nothing was charged. What you wrote is still here. Try again; if it keeps failing, GitHub may be having trouble.") : ""}
        <div class="spread"><p class="muted small" ${M.adding ? 'role="status"' : ""}>${M.adding ? "Making the draft in your bank on GitHub: a few seconds." : "Starting makes a draft of this question in your bank. Nothing is charged until you press Start planning."}</p>${C.btn(M.writeError || st === "draftfail" ? "Try again" : "Start planning", { kind: "primary", act: "start-planning", disabled: !!startWhy || M.adding, loading: M.adding, loadingLabel: "Starting…", reason: startWhy })}</div>
        ${MK.write.failSwitch()}`
      : `<div class="spread"><p class="muted small">Nothing is saved until you press Save draft in the form.</p>${C.btn("Open the form", { kind: "primary", act: "open-blank" })}</div>`;
    return `<div class="page page--narrow">${C.back(M.fromBook ? "#book" : "#questions", M.fromBook ? (MK.data.banks[M.bankId].book ? "The book" : "Questions") : "Questions", { verb: "Cancel" })}
      <h1 class="t-h1">New question</h1>
      ${MK.bookHandoff ? MK.bookHandoff() : ""}
      ${cards}
      <section class="card card--pad-l stack-l" aria-label="${road === "ai" ? "Describe it" : "Start from"}">${road === "ai" ? aiOpts : writeOpts}${common}</section>
      ${footer}
      ${C.note("Two roads, both first-class (plan principle 1). The AI road goes straight to the Planner: no billed Concierge turn (Q2). With no AI key, the AI card says so and the hand road is chosen; nothing is hidden.")}</div>`;
  },
};
MK.ACTIONS["new-road"] = (id) => { if (id === "ai" && !M.hasAiKey) { MK.toast("The AI author needs an AI key. Add one in Settings → AI keys.", { action: "Add a key", act: "go", arg: "settings-ai" }); return; } M.st.new = id === "ai" ? "ai" : "choose"; };
MK.ACTIONS["fill-describe"] = (text) => { M.form.describe = text; };
MK.ACTIONS["open-blank"] = () => { M.st.editor = "blank"; MK.go("edit-blank"); };
MK.ACTIONS.go = (hash) => { M.toast = null; MK.go(hash); };
MK.ACTIONS["new-cat"] = (v) => { M.form.newCat = v; };
MK.ACTIONS["start-planning"] = () => {
  if (MK.state("new") === "draftfail") M.st.new = "ai";
  // Read what was chosen now: the page redraws while the draft is being made.
  const cat = document.getElementById("new-cat")?.value || M.form.newCat;
  const ticked = [...document.querySelectorAll('input[name="new-lang"]:checked')].map((el) => el.value);
  if (cat) M.form.newCat = cat;
  if (ticked.length) M.form.newLangs = ticked;
  const text = (M.form.describe || "").trim() || "Make a question from the attached file.";
  return MK.afterSaving(() => {
    MK.placeStory({ kind: "new", text, cat: M.form.newCat, langs: M.form.newLangs || ["en"] });
    S().started = true; M.st.plan = "thinking"; MK.go("plan"); MK.planTimer();
  });
};

/* ---------- Plan ---------- */
let planTimeout;
MK.planTimer = () => { clearTimeout(planTimeout); planTimeout = setTimeout(() => { if (MK.state("plan") === "thinking") { M.st.plan = "questions"; MK.announce("Planner replied: two quick questions before I write the plan."); MK.render(); } }, 2600); };

/* The AI road ends where the story's bank goes: In Moodle on a linked bank, else at In your bank
   (flagged, as on a question's page); Send to Moodle only where there is a Moodle to send to. */
const roadHead = (current, extra = "") => {
  const added = S().addedToBank;
  const q = SQ(), end = MK.roadEnd(q), linked = storyLinked();
  return `<div class="qhead-bar">${C.back("#questions", "Questions")}
    <div class="qtitle-row"><div class="page-head__title"><h1 class="t-h1">${added ? "" : "New: "}${TITLE}</h1><div class="row-s">${added ? C.badge("In your bank · v1", "success") : C.badge("New · draft", "draft")}<span class="muted small">${fromNew() ? "From New question" : "From request #14"} · ${esc(q.cat)} · ${esc(langNames())}</span>${M.techNames ? '<span class="tech">branch question/factorise-monic · draft pull request #15</span>' : ""}</div></div>${extra}</div>
    <div class="road-row">${C.road(current, { end, lastSub: added && linked ? (S().sentToMoodle ? "4 Oct" : "to send") : "", lastAttention: added && linked && !S().sentToMoodle })}${current === "bank" && linked ? C.btn("Send to Moodle", { kind: "primary", icon: "send", href: "#moodle-send" }) : ""}</div>${MK.roadFlag("ai", end)}</div>`;
};

function planConversation(st) {
  const r = REQUEST();
  // Started from + New question: the author's own words go first, with no request around them.
  const parts = fromNew() ? [
    C.msgYou(`<p>${esc(S().origin.text)}</p>`),
    C.handoff("The Planner takes your description"),
  ] : [
    C.msgYou(`<p>${esc(r.body)}</p>`, { context: "from request #14 · Anna" }),
    C.handoff("The Planner takes the request"),
  ];
  if (offStory()) parts.push(C.note("Mockup: the Planner's replies, the plan and the drafts from here on are the factorising story's, the one real question this road is drawn with. A real Planner answers what you wrote.", { always: true }));
  const read = fromNew() ? "The description" : "The request";
  if (st === "thinking") {
    parts.push(C.msgAgent("planner", "", { live: [`${read}: monic quadratic, two distinct non-zero integer roots in [-5,5].`, "One input. Marks only for the factorised form: so the expanded", "x^2+bx+c itself must score 0. Factors in any order should be fine.", "Two things to confirm before the plan: the other order, and", "whether the expanded form really gets nothing. Ask both at once."] }));
    return parts.join("");
  }
  parts.push(C.msgAgent("planner", `<p>Two quick questions before I write the plan:</p><ol><li>Should the same factors in the other order get full marks? I'd say yes.</li><li>Should the expanded form, x² + bx + c itself, get no marks, since the point is to factorise? I'd say yes.</li></ol>`, { thought: "11 s", thoughtText: `${read}: monic quadratic, two distinct non-zero integer roots in [-5,5]. One input. Marks only for the factorised form... Two things to confirm before the plan.` }));
  if (st === "questions") return parts.join("");
  if (st === "error") {
    parts.push(C.errorCard("Anthropic refused your key, so the assistant stopped.", "Nothing was lost: the conversation so far is kept on this question's draft.", `${C.btn("Replace the key", { size: "sm", href: "#settings-ai" })}${C.btn("Carry on", { size: "sm", act: "mk-state", arg: "questions" })}`, "AuthenticationError: 401 invalid x-api-key (illustrative)"));
    return parts.join("");
  }
  parts.push(C.msgYou("<p>Yes to both.</p>"));
  parts.push(C.msgAgent("planner", "", { thought: "18 s", thoughtText: "Confirmed: order-free factors get full marks; the expanded form gets none. Defaults: penalty 0. Write the plan." }));
  parts.push(C.kindCard("Plan", `<dl class="plan-rows">
      <dt>What students see</dt><dd>Factorise x² + bx + c completely. One answer box.</dd>
      <dt>What changes</dt><dd>Two different whole-number roots between −5 and 5, never 0.</dd>
      <dt>How it's marked</dt><dd>Full marks for the factorised form, factors in any order. The expanded expression gets no marks. Decimals are refused, not marked.</dd>
      <dt>What they're told</dt><dd>If wrong: “Look for two numbers that multiply to c and add to b.” Afterwards: a worked solution with the two numbers.</dd>
      <dt>Answers we'll test</dt><dd>The right factors (full marks) · the factors in the other order (full marks) · the expanded expression (no marks) · wrong signs (no marks)</dd>
      <dt>Languages</dt><dd>${esc(langNames())}</dd>
      <dt>Your defaults</dt><dd>Penalty 0 for each wrong try · a later part that correctly uses a wrong earlier answer gets full marks</dd></dl>
      <details class="thinking"><summary>The plan as the Planner wrote it</summary><div class="thinking__text">GOAL: factorise a monic quadratic with two distinct non-zero integer roots in [-5, 5].
STRUCTURE: one algebraic input ans1; one PRT prt1.
RANDOMIZATION: alpha, beta = rand_with_prohib(-5, 5, [0]) with beta != alpha.
ANSWER TESTS: full marks only for the factorised form; the expanded form scores 0.
FEEDBACK: false branch: "Look for two numbers that multiply to c and add to b."
PRT/QTEST SUGGESTIONS: (x-a)(x-b); (x-b)(x-a); expanded; (x+a)(x+b).</div></details>
      <div class="row">${C.btn("Build it", { kind: "primary", act: "build-it" })}<span class="muted small">Want something different? Type it below.</span></div>`, { aria: "The Planner's plan" }));
  parts.unshift(C.note("Plan rows are the Planner's plan sections (agents/planner.py) in plain words. “Answers we'll test” is what the review's marks to confirm point back to. The Planner's words and its thinking here are illustrative; the question it leads to is real."));
  return parts.join("");
}

MK.SCREENS.plan = {
  title: "Plan",
  states: [["thinking", "Planner thinking"], ["questions", "Two questions"], ["plan", "Plan ready"], ["error", "Key refused"]],
  render() {
    let st = MK.state("plan"); if (st === "normal") st = "plan";
    S().started = true;
    const working = st === "thinking";
    const assistant = C.assistant({
      wide: true,
      body: planConversation(st),
      composer: { key: "plan", working, placeholder: st === "questions" ? "Reply to the Planner…" : "Ask for a change to the plan…" },
      activity: C.activity([["10:00:02", "You", fromNew() ? "Started a new question (draft made)" : "Started working on request #14 (draft made)"], ["10:00:03", "Planner", fromNew() ? "Read the description" : "Read the request"], ...(st !== "thinking" ? [["10:00:14", "Planner", "Asked 2 questions"]] : []), ...(st === "plan" ? [["10:01:05", "Planner", "Wrote the plan"]] : [])]),
    });
    const strip = `<div class="card card--sunken row-s small muted">${icon("question")}<span>The draft appears here once it passes STACK's tests.</span></div>`;
    return `<div class="page">${roadHead("plan")}<div class="conv-col" style="margin-inline:auto">${strip}${assistant}</div></div>`;
  },
};
MK.onSend = (key, text) => {
  if (key === "plan") {
    M.form["composer-plan"] = "";
    if (MK.state("plan") === "questions") { M.st.plan = "plan"; MK.toast("Sent. The Planner wrote the plan.", { done: true }); return true; }
    MK.toast("Sent to the Planner (mockup: the plan stays as it is)."); return true;
  }
  if (key === "review") { M.form["composer-review"] = ""; MK.ACTIONS["ask-changes-send"](); return true; }
  return undefined;
};

/* ---------- Build ---------- */
MK.buildSteps = () => S().build === 1 ? [
  { pill: "Choosing reference sheets", time: "0:04" },
  { pill: "Writing · attempt 1 of 3", time: "0:41" },
  { pill: "Writing · attempt 2 of 3", time: "1:12" },
  { pill: "Planner is reviewing", time: "1:58" },
  { pill: "Review ready", time: "2:12" },
] : [
  { pill: "Writing · attempt 1 of 3", time: "0:09" },
  { pill: "Writing · attempt 1 of 3", time: "0:38" },
  { pill: "Testing with STACK", time: "0:52" },
  { pill: "Planner is reviewing", time: "1:20" },
  { pill: "Review ready", time: "1:31" },
];
function buildRows(stepIndex, st) {
  const err = MK.samples.errors.quadAttempt1.message;
  const stopping = st === "stopping";
  const row = (state, text, aside = "", extra = "") => `<li class="step step--${state}"><span class="step__icon" aria-hidden="true">${state === "done" ? "✓" : state === "failed" ? "✕" : ""}</span><div>${text}${extra}</div><span class="step__aside">${aside}</span></li>`;
  const live = (lines) => `<div style="margin-top:6px">${C.thinkingLive("author", lines)}</div>`;
  const rows = [];
  if (S().build === 1) {
    rows.push(stepIndex === 0 ? row("current", "Choosing reference sheets") : row("done", "Chose 3 reference sheets", "", `<details class="thinking"><summary>Show</summary><div class="thinking__text">Authoring/Inputs/Input_syntax.md\nAuthoring/Answer_Tests/Form.md\nAuthoring/Feedback.md</div></details>`));
    if (stepIndex >= 1) rows.push(stepIndex === 1 ? row("current", "Attempt 1 · writing the draft", "", stopping ? '<p class="small muted">Stopping after this step</p>' : live(["Variables: alpha, beta from rand_with_prohib(-5,5,[0]), beta != alpha.", "b: -(alpha+beta); c: alpha*beta; ta: (x-alpha)*(x-beta).", "One node comparing ans1 with ta. False feedback with c and b.", "Writing the question variables now…"])) : row("done", "Attempt 1 · wrote a draft", "", C.thinking("52 s", "Variables: alpha, beta from rand_with_prohib(-5,5,[0])...")));
    if (stepIndex >= 2) {
      rows.push(row("failed", "STACK found a problem", "", `<div class="step__quote">${esc(err)}</div><details class="thinking"><summary>What this means</summary><div class="thinking__text">A bracket isn't closed in the question variables, so STACK can't read them. The AI author gets STACK's exact words and tries again by itself. This is normal, not an error you need to act on.</div></details>`));
      rows.push(stepIndex === 2 ? row("current", "Attempt 2 of 3 · fixing it", "", stopping ? '<p class="small muted">Stopping after this step</p>' : live(["STACK says line 3: a ')' is missing before ';'.", "beta: rand_with_prohib(-5, 5, [0, alpha]);", "Fixed. Re-running the checks."])) : row("done", "Attempt 2 of 3 · fixed it", "", C.thinking("31 s", "STACK says line 3: a ')' is missing before ';'. Fixed.")));
    }
    if (stepIndex >= 3) {
      rows.push(row("done", "Passed STACK's tests", "", '<p class="small muted">The draft builds; its question tests ran.</p>'));
      rows.push(stepIndex === 3 ? row("current", "Planner reviews the draft", "", stopping ? '<p class="small muted">Stopping after this step</p>' : C.thinkingLive("planner", ["Draft 1 passed on attempt 2. Plan items all present.", "Test answers: the expanded form scored 1 but the plan said 0.", "That needs the author's decision: one mark to confirm."])) : row("done", "Planner reviewed the draft", ""));
    } else rows.push(row("pending", "Planner reviews the draft"));
  } else {
    rows.push(row("done", "Reused the 3 reference sheets"));
    rows.push(stepIndex <= 1 ? row("current", "Attempt 1 · changing how it's marked", "", live(["The plan says the expanded form must get 0.", "AlgEquiv accepts anything equal in value: switch to FacForm,", "which also checks the answer is factorised. Test option: x."])) : row("done", "Attempt 1 · changed how it's marked", "", C.thinking("29 s", "AlgEquiv accepts anything equal in value: switch to FacForm.")));
    if (stepIndex >= 2) rows.push(stepIndex === 2 ? row("current", "Testing the draft with STACK…") : row("done", "Passed STACK's tests"));
    if (stepIndex >= 3) rows.push(stepIndex === 3 ? row("current", "Planner reviews the draft", "", C.thinkingLive("planner", ["Draft 2: FacForm. The expanded form now scores 0.", "All four planned answers get the planned marks."])) : row("done", "Planner reviewed the draft"));
    else rows.push(row("pending", "Planner reviews the draft"));
  }
  return `<ol class="steps">${rows.join("")}</ol>`;
}
function buildCard(stepIndex, st) {
  const step = MK.buildSteps()[stepIndex];
  const stop = st === "stopping" ? '<span class="muted small">Stopping…</span>' : C.btn("Stop", { kind: "stop", size: "sm", icon: "stop", act: "stop-run", focusKey: "card-stop" });
  return C.kindCard(`Build ${S().build}`, buildRows(stepIndex, st), { live: true, right: `<span class="row-s"><span class="run-pill__time">${esc(step.time)}</span>${stop}</span>`, aria: `Build ${S().build}, in progress` });
}
function draftFrame(stepIndex) {
  const key = S().build === 1 ? "quad" : "quad2";
  if (stepIndex < 3) return `<section class="preview-frame" aria-label="The draft"><div class="preview-frame__bar"><span class="eyebrow">The draft</span></div><div class="preview-frame__body"><p class="muted">The draft appears here as soon as it passes STACK's tests. You'll be able to try it while the Planner reviews it.</p></div></section>`;
  return C.preview(key, { pk: `${key}:build`, title: `Draft ${S().build} · the Planner is reviewing it`, banner: "" });
}

MK.SCREENS.build = {
  title: "Build",
  states: [["s0", "Choosing sheets"], ["s1", "Attempt 1"], ["s2", "STACK problem, attempt 2"], ["s3", "Passed, reviewing"], ["pause", "Pause"], ["stopping", "Stopping"], ["stopped", "Stopped"], ["failed", "3 attempts failed"], ["down", "STACK down"]],
  render() {
    let st = MK.state("build"); if (st === "normal") st = "s" + S().buildStep;
    S().started = true;
    const stepIndex = /^s\d$/.test(st) ? +st[1] : st === "stopping" ? Math.max(1, S().buildStep) : st === "pause" ? 0 : 2;
    S().buildStep = Math.min(stepIndex, 4);
    const convo = [
      C.msgYou("<p>Build it.</p>"),
      C.msgAgent("planner", "<p>Locked in. Building now.</p>"),
      S().build === 2 ? C.msgYou("<p>Your decision: Ask for changes. The expanded form must get no marks; students must factorise.</p>") + C.msgAgent("planner", "<p>Got it: the expanded form must score 0. Build 2 starts now, keeping Draft 1 and changing how it's marked.</p>") : "",
    ].join("");
    let pinned = "", foot;
    if (st === "pause") {
      pinned = "";
      foot = `<div class="continue-bar" role="group" aria-label="Build 2 is waiting"><p><b>Build 2 starts next</b>, with the AI author on high effort, as you agreed with the Planner.</p><div class="btn-group">${C.btn("Continue", { kind: "primary", act: "build-continue" })}${C.btn("Stop", { kind: "stop", icon: "stop", act: "stop-run" })}${C.btn("Change settings first", { kind: "quiet", href: "#settings-assistant" })}</div></div>`;
    } else if (st === "stopped") {
      pinned = `<div class="card stack-s" role="status"><p><b>Stopped by you at 1:32.</b> Nothing more runs or is billed. Anything saved before stopping stays on this question's draft.</p><div class="btn-group">${C.btn("Carry on", { act: "build-restart" })}${C.btn("New conversation", { kind: "quiet", act: "toast", arg: "A new conversation on the same draft." })}</div></div>`;
      foot = C.composer({ key: "build", placeholder: "Ask the Planner…" });
    } else if (st === "failed") {
      pinned = `<div class="err-card" role="alert"><p class="err-card__title">${icon("alert")}<span>It didn't pass STACK's tests after 3 attempts.</span></p><p class="small">The last problem was:</p><div class="step__quote">${esc(MK.samples.errors.quadAttempt1.message)}</div><p class="small">Nothing was lost: the last draft is saved, and your bank is unchanged.</p><div class="btn-group">${C.btn("Try again with a hint…", { kind: "primary", act: "toast", arg: "Type a hint below; it goes with the next build." })}${C.btn("Open the draft in the editor", { href: "#edit-quad" })}${C.btn("Keep as draft for later", { kind: "quiet", act: "toast", arg: "Kept as a draft." })}${C.btn("Discard", { kind: "quiet", act: "dialog", arg: "discard" })}</div>${C.note("Illustrative: in this story the build passes on attempt 2. This is how a third failure would look; the quoted message is STACK's real one.")}</div>`;
      foot = C.composer({ key: "build", placeholder: "A hint for the AI author…" });
    } else if (st === "down") {
      pinned = C.errorCard("The AI author can't test its draft because STACK isn't answering.", "It stopped here; the draft is saved. Nothing more runs or is billed.", C.btn("Carry on when it's back", { act: "build-restart" }));
      foot = C.composer({ key: "build" });
    } else {
      pinned = buildCard(stepIndex, st);
      foot = C.composer({ key: "build", working: true, placeholder: "You can type while it works; Send waits." });
    }
    // Below 1200 px the build card folds away with the assistant: its one line keeps the step in view.
    const peek = st === "failed" ? { icon: "alert", text: "Didn't pass STACK's tests after 3 attempts" }
      : st === "down" ? { icon: "alert", text: "Stopped: STACK isn't answering" }
        : st === "stopped" ? { icon: "stop", text: "Stopped by you" }
          : st === "pause" ? { icon: "clock", text: "Build 2 waits: Continue or Stop" }
            : st === "stopping" ? { icon: "clock", text: "Stopping after this step" }
              : { icon: "clock", text: MK.buildSteps()[stepIndex].pill };
    const assistant = C.assistant({
      body: convo, pinned, foot, peek,
      activity: C.activity([["10:02:11", "Planner", "Plan locked in"], ["10:02:12", "—", `Build ${S().build} starts`], ["10:02:15", "Reference picker", "Chose Authoring/Inputs/Input_syntax.md, Authoring/Answer_Tests/Form.md, Authoring/Feedback.md"], ["10:02:16", "AI author", "Writing the draft (attempt 1 of 3)"], ...(stepIndex >= 2 ? [["10:03:01", "STACK", esc(MK.samples.errors.quadAttempt1.message)], ["10:03:02", "AI author", "Writing the draft (attempt 2 of 3)"]] : []), ...(stepIndex >= 3 ? [["10:03:44", "STACK", "Passed: the draft builds"], ["10:03:45", "Planner", "Reviewing the draft"]] : [])]),
    });
    const head = roadHead("build");
    const longNote = st === "s1" ? `<p class="muted small">After 3 minutes in one step a calm line appears: “Still writing. Long questions can take several minutes; you can stop at any time.” No duration is ever promised.</p>` : "";
    const main = `${draftFrame(stepIndex)}${longNote}${C.note("Stop is one control in three places: the top-bar pill, the build card, and the composer, where Send became Stop (Ctrl+. too; Esc never stops). A STACK test or a save finishes first (“Stopping after this step”). Elapsed time only; no cost appears anywhere during a run. Build 2 (a new try after your feedback) is named apart from “attempt 2 of 3” (an automatic retry). Times are illustrative; STACK's error is real.")}`;
    const cards = `${draftFrame(stepIndex)}${MK.qcard("Where it is", C.road("build", { end: MK.roadEnd(SQ()) }))}`;
    return MK.questionLayout({ head, main, assistant, cards });
  },
};
let buildTimer;
function playBuild(from = 0) {
  clearTimeout(buildTimer);
  S().buildStep = from; S().buildPlaying = true; M.st.build = "s" + from;
  const delays = [1400, 3200, 3400, 3000];
  const tick = () => {
    if (!S().buildPlaying) return;
    const st = MK.state("build");
    if (!/^s\d$/.test(st)) { S().buildPlaying = false; return; }
    if (S().buildStep < 3) {
      S().buildStep += 1; M.st.build = "s" + S().buildStep;
      MK.announce(MK.buildSteps()[S().buildStep].pill);
      if (M.route === "build") MK.render(); else MK.render();
      buildTimer = setTimeout(tick, delays[S().buildStep]);
    } else {
      S().buildPlaying = false;
      M.st.review = S().build === 1 ? "confirm" : "draft2";
      S().lastPhase = "review";
      MK.announce(`Review of draft ${S().build} is ready.`);
      if (M.route === "build") MK.go("review"); else MK.render();
    }
  };
  buildTimer = setTimeout(tick, delays[from]);
}
MK.ACTIONS["build-it"] = () => { S().build = 1; S().reviewMark = null; playBuild(0); MK.go("build"); };
MK.ACTIONS["build-continue"] = () => { playBuild(0); };
MK.ACTIONS["build-restart"] = () => { playBuild(S().buildStep || 1); };
MK.ACTIONS["stop-run"] = () => {
  const phase = MK.storyPhase && MK.storyPhase();
  if (!phase) { MK.toast("Nothing is running."); return; }
  if (phase === "review" || phase === "waiting") { S().ended = true; S().lastPhase = null; MK.toast("Conversation ended. Your draft stays; you can come back to it.", { done: true }); return; }
  if (M.route !== "build") { MK.toast("Stopped. Nothing more runs or is billed.", { done: true }); S().ended = true; return; }
  clearTimeout(buildTimer); S().buildPlaying = false;
  M.st.build = "stopping"; MK.announce("Stopping after this step");
  setTimeout(() => { M.st.build = "stopped"; MK.announce("Stopped. Nothing more runs or is billed."); MK.render(); }, 1600);
};
// "Jump to what needs you": below 1200 px that opens the assistant's sheet too, where the run is.
MK.ACTIONS["go-run"] = () => { const phase = MK.storyPhase && MK.storyPhase(); if (!phase) return; M.sheetOpen = true; M.sheetOpenNext = true; MK.go(phase === "review" ? "review" : M.route === "plan" ? "plan" : "build"); setTimeout(() => document.getElementById("assistant")?.focus(), 50); };
MK.onState = (screen, st) => {
  if (screen === "build" && /^s\d$/.test(st)) { clearTimeout(buildTimer); S().buildPlaying = false; S().buildStep = +st[1]; S().ended = false; }
  if (screen === "review" && st === "no" && !M.form["composer-review"]) M.form["composer-review"] = "A student who types the expanded expression should get no marks; they must factorise.";
  if (screen === "review") { S().ended = false; S().addedToBank = st === "added"; S().reviewMark = st === "no" ? "no" : st === "confirm" ? null : S().reviewMark; S().build = st === "draft2" || st === "added" ? 2 : st === "handedit" ? 2 : 1; }
  if (screen === "plan") { S().ended = false; S().addedToBank = false; }
};

/* ---------- Review ---------- */
function reviewPanel(st) {
  const d2 = S().build === 2;
  const sample = MK.samples[d2 ? "quad2" : "quad"];
  const g = sample.grades; // [right factors, expanded, other order, wrong signs] measured on variant 6
  const asPlanned = [g[0].scores.prt1 === 1, g[1].scores.prt1 === 0, g[2].scores.prt1 === 1, g[3].scores.prt1 === 0].filter(Boolean).length;
  const mark = S().reviewMark;
  const facts = `<h2 class="eyebrow">From STACK</h2><ul class="fact-list"><li><span class="ok">${icon("check")}</span>It builds</li>
    <li><span class="${asPlanned === 4 ? "ok" : "bad"}">${icon(asPlanned === 4 ? "check" : "alert")}</span>${asPlanned} of 4 question tests as planned</li>
    <li><span class="ok">${icon("check")}</span>Your own answer gets full marks</li></ul>`;
  const words = d2
    ? C.msgAgent("planner", "<p>The expanded form now gets no marks: the answer test is FacForm, which checks that the answer is factorised as well as equal. All four answers we planned to test get the marks you planned. Nothing needs your decision.</p>", { thought: "16 s", thoughtText: "Draft 2: FacForm. Expanded scores 0 with STACK's own 'Your answer is not factored.' All four planned marks match." })
    : C.msgAgent("planner", "<p>It passed STACK's tests on the second attempt. Everything in the plan is there. One mark needs your decision.</p>", { thought: "21 s", thoughtText: "Draft 1 passed on attempt 2. Plan items all present. The expanded form scored 1 but the plan said 0." });
  const marks = d2 ? "" : `<h2 class="eyebrow">Marks to confirm (${mark ? 0 : 1} left)</h2>` + C.markCard({
    situation: "A student types the expanded expression, <b>x^2+2*x-15</b> (in this variant: \\(x^2+2x-15\\)).",
    planned: "no marks", stackGave: "full marks (1)", yesLabel: "Yes, keep full marks", answer: mark,
    fixText: "a student who types the expanded expression should get no marks; they must factorise.", tryAnswer: "x^2+2*x-15",
  });
  const added = S().addedToBank;
  let decision;
  // On a bank with no Moodle link the receipt only confirms: Download for Moodle stays one click away in the question's More.
  if (added) decision = `<div class="receipt" role="status"><p class="row-s"><span class="ok">${icon("check")}</span><b>Added to your bank as version 1.</b></p>${storyLinked() ? `<p class="small">Not in Moodle yet. Moodle gets it when you send.</p><div class="btn-group">${C.btn("Send to Moodle", { icon: "send", href: "#moodle-send" })}${C.btn("Download a file instead", { kind: "quiet", act: "download-story" })}</div>` : ""}</div>`;
  else if (mark === "no") decision = `<div class="decision-bar">${C.btn("Add to bank", { disabled: true, reason: "A marking mistake can't go into the bank. Ask for changes, or say it's right after all." })}
      <div class="stack-s"><p class="label">Ask for changes</p>${C.composer({ key: "review", placeholder: "What should change?", sendLabel: "Send to the Planner", sendPrimary: true })}
      <fieldset class="row-s small" style="border:0;padding:0;margin:0"><legend class="sr-only">Draft</legend><label class="check"><input type="radio" name="keep" checked><span>Keep this draft and change it</span></label><label class="check"><input type="radio" name="keep"><span>Start again from scratch</span></label></fieldset></div>
      <p class="small">${C.btn("Keep as draft for later", { kind: "quiet", size: "sm", act: "keep-draft" })} · ${C.btn("Discard this draft", { kind: "quiet", size: "sm", act: "dialog", arg: "discard" })}</p></div>`;
  else {
    const canAdd = d2 || mark === "yes";
    decision = `<div class="decision-bar">${C.btn("Add to bank", { kind: "primary", act: "dialog", arg: "add-to-bank-ai", disabled: !canAdd, reason: canAdd ? "" : "Confirm 1 mark first" })}
      ${C.btn("Ask for changes…", { act: "ask-changes" })}
      <p class="small">${C.btn("Keep as draft for later", { kind: "quiet", size: "sm", act: "keep-draft" })} · ${C.btn("Discard this draft", { kind: "quiet", size: "sm", act: "dialog", arg: "discard" })}</p></div>`;
  }
  const handEdit = st === "handedit" ? `<div class="edit-card" role="status"><p><b>You edited by hand:</b> General feedback. Saved as a draft.</p><p class="small">The Planner sees this with your next message.</p><div>${C.btn("Tell the Planner now", { size: "sm", act: "toast", arg: "Told the Planner: “I edited the general feedback by hand.” (sent as your message)" })}</div></div>` : "";
  const body = `${C.msgYou("<p>Build it.</p>")}${d2 ? C.msgYou("<p>Your decision: Ask for changes. The expanded form must get no marks; students must factorise.</p>") : ""}
    <p class="status-line">${icon("check")}<span>Build ${S().build} · passed on attempt ${d2 ? 1 : 2} · ${d2 ? "1:31" : "2:12"}</span></p>
    ${C.kindCard(`Review of draft ${S().build}`, `${words}${facts}`, { aria: `Review of draft ${S().build}` })}${handEdit}
`;
  return { body, pinned: `${marks}${decision}` };
}
function reviewMain(st) {
  const d2 = S().build === 2;
  const key = d2 ? "quad2" : "quad";
  const tab = M.form.reviewTab || "try";
  const tabs = C.tabs("The draft", [{ id: "try", label: "Try it" }, { id: "changed", label: "What changed" }, { id: "tests", label: "Question tests", count: 4 }], tab, { act: "review-tab", panel: "review-panel" });
  let content;
  if (tab === "changed") content = d2 ? `<section class="card stack"><h2 class="t-h3">Draft 1 → Draft 2</h2>
      <div class="diff-line"><span><b>Potential response tree prt1 › Node 1 › Answer test</b></span><span><span class="diff-del">AlgEquiv</span> → <span class="diff-add">FacForm</span></span></div>
      <div class="diff-line"><span><b>Potential response tree prt1 › Node 1 › Test options</b></span><span><span class="muted">(none)</span> → <span class="diff-add">x</span></span></div>
      <div class="diff-line"><span>Question variables · Question text · General feedback · Question tests</span><span class="muted">unchanged</span></div>
      ${C.btn("Show the XML difference", { kind: "quiet", size: "sm", act: "toast", arg: "The raw XML difference opens read-only." })}</section>` : C.empty("This is the first draft: nothing to compare.", "From Draft 2 on, this shows each change in Moodle's terms.");
  else if (tab === "tests") {
    const g = MK.samples[key].grades;
    const plan = [["The right factors", "(x-3)*(x+5)", 1], ["The expanded expression", "x^2+2*x-15", 0], ["The factors in the other order", "(x+5)*(x-3)", 1], ["Wrong signs", "(x+3)*(x-5)", 0]];
    content = `<div class="table-wrap"><table class="dtable"><caption class="sr-only">Question tests on variant 6</caption><thead><tr><th scope="col">Test</th><th scope="col">Typed</th><th scope="col">Expected</th><th scope="col">STACK gave</th><th scope="col">Ended at</th></tr></thead><tbody>
      ${plan.map(([d, a, exp], i) => { const s = g[i].scores.prt1; return `<tr><td class="wrap">${esc(d)}</td><td><code>${esc(a)}</code></td><td class="num">${exp}</td><td class="num">${s === exp ? `<span class="ok">${icon("check")}</span>` : `<span class="bad">${icon("alert")}</span>`} ${s}</td><td>Node 1 · if ${s ? "true" : "false"}${M.techNames ? ` <span class="tech">prt1-1-${s ? "T" : "F"}</span>` : ""}</td></tr>`; }).join("")}</tbody></table></div>
      <p class="muted small">On variant 6. Marks measured on STACK; penalty 0 on every test: your default (Settings → Question defaults).</p>`;
  } else content = C.preview(key, { pk: `${key}:review`, title: `Draft ${S().build} · try it as a student` });
  return `${tabs}<div id="review-panel" role="tabpanel" aria-labelledby="tab-${tab}" class="stack">${content}</div>${C.note(`Measured on STACK (variant 6): Draft 1 (AlgEquiv, the reference file as it is) gives x^2+2*x-15 full marks; Draft 2 (FacForm, test option x) gives it 0 with STACK's own “Your answer is not factored.” Clear-cut decisions are buttons the server checks; Add to bank stays off until every mark is confirmed (decision 4). The receipt follows what was recorded, never the click. During a review, the marks to confirm and the decision stay pinned in view, as the build card does during a build.`)}`;
}
MK.SCREENS.review = {
  title: "Review",
  states: [["confirm", "1 mark to confirm"], ["no", "No, fix it"], ["draft2", "Draft 2 ready"], ["added", "Added to bank"], ["handedit", "Edited by hand meanwhile"]],
  render() {
    let st = MK.state("review"); if (st === "normal") st = "confirm";
    S().started = true;
    if (st === "added") S().addedToBank = true;
    const panel = reviewPanel(st);
    // Below 1200 px the assistant folds to a bar: its one line says what the review waits for.
    const mark = S().reviewMark;
    const peek = S().addedToBank ? null
      : S().build === 1 && mark === null ? { icon: "alert", text: "1 mark to confirm" }
        : mark === "no" ? { icon: "alert", text: "Say what should change" }
          : { icon: "check", text: "Review ready: add to bank or ask for changes" };
    const assistant = C.assistant({
      body: panel.body, pinned: panel.pinned, peek,
      foot: S().addedToBank ? C.composer({ key: "review", placeholder: "Ask the Planner…" }) : "",
      activity: C.activity([["10:03:44", "STACK", "Passed: the draft builds"], ["10:03:45", "Planner", "Reviewing the draft"], ["10:04:20", "Planner", "Review: 1 mark to confirm"]]),
    });
    const head = roadHead(S().addedToBank ? "bank" : "review");
    const cards = `${C.preview(S().build === 2 ? "quad2" : "quad", { pk: "review-card", title: `Draft ${S().build}` })}
      <details class="fold qcard"><summary>Question tests (4) <span class="fold__sum">${S().build === 2 ? "4" : "3"} of 4 as planned</span></summary><div class="fold__body small">${["The right factors: full marks", "The expanded expression: no marks", "The factors in the other order: full marks", "Wrong signs: no marks"].map((t) => `<p>${t}</p>`).join("")}</div></details>
      <details class="fold qcard"><summary>What changed <span class="fold__sum">${S().build === 2 ? "answer test AlgEquiv → FacForm" : "first draft"}</span></summary><div class="fold__body small"><p>${S().build === 2 ? "Potential response tree prt1 › Node 1 › Answer test: AlgEquiv → FacForm; Test options: x" : "This is the first draft: nothing to compare."}</p></div></details>`;
    return MK.questionLayout({ head, main: reviewMain(st), assistant, cards });
  },
};
MK.ACTIONS["review-tab"] = (t) => { M.form.reviewTab = t; };
MK.ACTIONS.mark = (v) => { S().reviewMark = v === "reset" ? null : v; M.st.review = v === "no" ? "no" : "confirm"; if (v === "no") M.form["composer-review"] = "A student who types the expanded expression should get no marks; they must factorise."; };
MK.ACTIONS["try-answer"] = (a) => { M.previewAnswers["quad:review"] = { ans1: a }; M.form.reviewTab = "try"; MK.ACTIONS["preview-check"]("quad:review"); };
MK.ACTIONS["ask-changes"] = () => { S().reviewMark = "no"; M.st.review = "no"; M.form["composer-review"] = M.form["composer-review"] || ""; setTimeout(() => document.getElementById("composer-review")?.focus(), 30); };
MK.ACTIONS["ask-changes-send"] = () => { S().build = 2; S().reviewMark = null; M.form.reviewTab = "try"; playBuild(0); MK.go("build"); };
/* The receipt's download is the story's question, wherever the page was opened from. */
MK.ACTIONS["download-story"] = () => { M.questionId = "quad"; M.dialog = { id: "download" }; };
MK.ACTIONS["keep-draft"] = () => { S().ended = true; MK.toast("Kept as a draft. It stays on this question until you come back.", { done: true }); MK.go("drafts"); };
MK.DIALOGS.discard = () => C.dialog("Discard this draft?", `<p>Your bank keeps its current version. The draft's work is deleted${fromNew() ? "." : ", and the request goes back to “nobody is working on it”."}</p>`, `${C.btn("Keep it", { act: "close-dialog" })}${C.btn("Discard", { kind: "danger", act: "do-discard" })}`, { alert: true });
MK.ACTIONS["do-discard"] = () => { M.dialog = null; S().started = false; S().ended = true; delete M.claimed.r14; MK.toast("Discarded. Your bank wasn't changed.", { done: true }); MK.go(fromNew() ? "questions" : "requests"); };
MK.DIALOGS["add-to-bank-ai"] = () => C.dialog("Add this draft to your bank?", `
  ${MK.write.problem("add it to your bank", "Your draft is safe, and your bank wasn't changed.")}
  <p>It becomes version 1 of <b>${TITLE}</b>, in the category ${esc(SQ().cat)}.</p>
  <dl class="kv small"><dt>Question tests</dt><dd>4 of 4 as planned (checked 1 min ago)</dd><dt>Marks you confirmed</dt><dd>${S().build === 2 ? "none needed" : "1"}</dd>${storyLinked() ? "<dt>Moodle</dt><dd>Not sent yet: Moodle gets it when you send.</dd>" : ""}</dl>
  ${MK.write.failSwitch()}`,
  MK.write.foot("Add to bank", { act: "do-add-ai", loadingLabel: "Adding…", saying: "Saving it to your bank on GitHub: a few seconds." }), { blocking: M.adding });
MK.ACTIONS["do-add-ai"] = () => MK.afterSaving(() => { M.dialog = null; S().addedToBank = true; S().lastPhase = null; M.st.review = "added"; delete M.claimed.r14; MK.toast("Added to your bank as version 1.", { done: true, ...(storyLinked() ? { action: "Send to Moodle", act: "go", arg: "moodle-send" } : {}) }); MK.announce("Added to your bank as version 1"); });
})();
